from collections import deque
from math import isclose

import cv2


class MatchingConsumer:
    def __init__(self, frame_queue_limit=20, gaze_queue_limit=200, tolerance=0.005):
        self.frame_queue = deque(maxlen=frame_queue_limit * 2) #hard limits
        self.gaze_queue = deque(maxlen=gaze_queue_limit * 2)
        self.frame_queue_limit = frame_queue_limit
        self.gaze_queue_limit = gaze_queue_limit
        self.tolerance = tolerance

    def next_match(self):
        """Match the oldest frame to the nearest buffered gaze within tolerance.

        Both streams must be ordered by timestamp in seconds. Return (None, None)
        while waiting, or (frame, None) when a frame must be shown without gaze.
        """

        #guards
        gaze = self.gaze_queue
        while len(gaze) > self.gaze_queue_limit:
            gaze.popleft()
        if not self.frame_queue: #no frame
            return None, None

        frame_ts = self.frame_queue[0][0] #peek first frame timestamp

        while gaze: #check through gaze data
            if gaze[0][0] >= frame_ts - self.tolerance:
                break #we found gaze data after frame (with tolerance)
            gaze.popleft()
        else: #run out of gaze data
            if len(self.frame_queue) > self.frame_queue_limit:
                return self.frame_queue.popleft(), None #frame queue full, return oldest for rendering
            return None, None #buffer the frame, try to match next iteration

        #after break - found gaze data after frame with tolerance
        frame = self.frame_queue.popleft()
        if gaze[0][0] > frame_ts + self.tolerance:
            return frame, None #gaze data passed this frame, release frame

        #compare the samples on both sides of the frame, ties go to earlier
        while len(gaze) > 1 and gaze[1][0] <= frame_ts:
            gaze.popleft()
        if len(gaze) > 1 and gaze[1][0] - frame_ts < frame_ts - gaze[0][0]:
            gaze.popleft()
        return frame, gaze.popleft()


class OffsetEditor:
    window = "Gaze offset correction"
    calibration_path = "export/gaze_remap_calibration.bin"
    moves = {
        "w": (0, -1),
        "a": (-1, 0),
        "s": (0, 1),
        "d": (1, 0),
    }

    def __init__(self, headset, side):
        self.headset = headset
        self.side = side
        self.frame = None
        self.point = None
        self.snapshot = None
        self.saved_offset = headset.load_offset(self.calibration_path)
        self.active_offset = self.saved_offset

    def pixel_offset(self, image):
        height, width = image.shape[:2]
        x, y = self.active_offset
        return x * width, y * height

    @staticmethod
    def label(image, text):
        for color, thickness in (((0, 0, 0), 4), ((255, 255, 255), 1)):
            cv2.putText(image, text, (12, 30), cv2.FONT_HERSHEY_SIMPLEX,
                        0.65, color, thickness, cv2.LINE_AA)

    def show(self, frame, point):
        self.frame, self.point = frame, point
        preview = self.headset.unwrap(frame, self.side)
        if point is not None:
            corrected = point + self.pixel_offset(preview)
            cv2.circle(preview, corrected.round().astype(int), 10, (0, 0, 255), 2)
        hint = "O: offset correction"
        if self.active_offset != self.saved_offset:
            hint += "   P: save offset"
        self.label(preview, hint)
        cv2.imshow("frame", preview)

    def apply_offset(self):
        height, width = self.snapshot.shape[:2]
        dx, dy = self.offset
        self.active_offset = (dx / width, dy / height)
        if all(isclose(a, b, abs_tol=1e-12) for a, b in zip(self.active_offset, self.saved_offset)):
            self.active_offset = self.saved_offset

    def handle_key(self, key):
        key = chr(key).lower() if key >= 0 else ""
        if self.snapshot is None:
            if key == "p" and self.active_offset != self.saved_offset:
                self.headset.save_calibration(self.calibration_path, self.side, self.active_offset)
                self.saved_offset = self.active_offset
                return
            if key != "o" or self.point is None:
                return
            # Remap once more to freeze a clean image without the live overlays.
            self.snapshot = self.headset.unwrap(self.frame, self.side)
            self.raw_point = self.point.copy()
            self.offset = self.pixel_offset(self.snapshot)
            self.original = (self.raw_point + self.offset).round().astype(int)
        elif cv2.getWindowProperty(self.window, cv2.WND_PROP_VISIBLE) < 1:
            self.snapshot = None
            return
        elif key in self.moves:
            dx, dy = self.moves[key]
            self.offset = (self.offset[0] + dx, self.offset[1] + dy)
        elif key == "r":
            self.offset = (0, 0)
        elif key in ("\r", "\n", "\x1b"):
            if key != "\x1b":
                self.apply_offset()
            cv2.destroyWindow(self.window)
            self.snapshot = None
            return
        else:
            return

        preview = self.snapshot.copy()
        cv2.circle(preview, self.original, 14, (150, 150, 150), 3)
        corrected = (self.raw_point + self.offset).round().astype(int)
        cv2.circle(preview, corrected, 10, (0, 0, 255), 2)
        self.label(preview, "WASD: move   R: reset   Enter: apply   Esc: cancel")
        cv2.imshow(self.window, preview)


if __name__ == "__main__":
    import numpy as np
    # Workaround for https://github.com/opencv/opencv/issues/21952
    cv2.imshow("cv/av bug", np.zeros(1))
    cv2.destroyAllWindows()

    from streaming import NeonClient, ScrcpyClient, MinScrcpyClient
    import const
    import time
    from adbutils import adb

    def main():
        from devices import Neon, Headset
        import argparse
        import sys
        import json

        side = 0
        scale = 1

        parser = argparse.ArgumentParser()
        parser.add_argument('-i', '--ip', help='Neon IP', type=str)
        parser.add_argument('-p', '--port', help='Neon port', type=int, default=8080)
        parser.add_argument('-d', '--di', help='Adb device index', type=int, default=0)
        parser.add_argument('-s', '--split-fix', help='Replace scrcpy cropping with NumPy horizontal split', action='store_true')
        parser.add_argument('-r', '--record', help='Automatically start and stop recording on the Companion app', action='store_true')
        args = parser.parse_args()

        info = {}
        headset = Headset(scale)
        matcher = MatchingConsumer()
        editor = OffsetEditor(headset, side)
        client_gaze = NeonClient(args.ip, args.port, record=args.record)
        neon = Neon(client_gaze.ip, client_gaze.port)
        device = adb.device_list()[args.di]
        side_region = side if headset.inverted_stereo is False else (1 - side)
        region = ("0.0:0.0:0.5:1.0", "0.5:0.0:1.0:1.0")[side_region]
        max_width=headset.target_img_size[0]
        if args.split_fix is True:
            region = "0.0:0.0:1.0:1.0"
            max_width = max_width << 1
        client_frame = MinScrcpyClient(device=device, width=max_width, height=headset.target_img_size[1], crop=region)
        
        def on_gaze_data(data):
            matcher.gaze_queue.append((data.timestamp_unix_seconds + client_gaze.offset * 0.001, data))
            return
        client_gaze.add_listener(const.PlEvents.GAZE_DATA, on_gaze_data)

        def on_frame(frame, pts):
            if args.split_fix is True:
                frame = np.hsplit(frame, 2)[side_region]
            matcher.frame_queue.append((pts + client_frame.offset * 0.001, frame))
            return
        client_frame.add_listener(const.ScrcpyEvents.FRAME, on_frame)

        client_gaze.start()
        client_frame.start()

        try:
            while(True):
                frame, gaze = matcher.next_match()
                if frame is not None:
                    point = None
                    if gaze is not None:
                        gaze_dir = neon.get_gaze_dir(gaze[1])
                        point = headset.wrap(gaze_dir, side)
                    editor.show(frame[1], point)
                waitedKey = cv2.waitKey(10)
                editor.handle_key(waitedKey)
        except KeyboardInterrupt:
            pass

        client_gaze.stop()
        client_frame.stop()

        info["offset_start_ms"] = client_gaze.offset - client_frame.offset #Gaze Time = Frame Time - (Gaze Offset - Frame Offset) -> Gaze Time = Frame Time - offset_start_ms
        with open("data/info.json", "w") as f:
            json.dump(info, f)
        return
    
    def test_neon():
        client = NeonClient("192.168.1.27", 8080)
        
        def on_gaze_data(data):
            print(data.timestamp_unix_seconds)
            return
        
        client.add_listener(const.PlEvents.GAZE_DATA, on_gaze_data)
        
        client.start()
        time.sleep(10)
        client.stop()
        return
        
    def test_scrcpy():
        import av
        import fractions
        device = adb.device_list()[0]
        client = ScrcpyClient(device=device, max_width=1032,bitrate=1600000, max_fps=20, send_frame_meta=True, crop="2064:2208:0:0")
        
        def on_frame(frame, pts):
            cv2.imshow("frame", frame)
            cv2.waitKey(1)
            return
        
        container = av.open("out.mp4", mode='w')
        stream = container.add_stream('h264')
        def on_packet(packet, codec, pts):
            packet.time_base = fractions.Fraction(1, 20)
            packet.pts = pts
            stream.width = codec.width
            stream.height = codec.height
            stream.pix_fmt = 'yuv420p'
            container.mux(packet)
            return
        
        client.add_listener(const.ScrcpyEvents.FRAME, on_frame)
        client.add_listener(const.ScrcpyEvents.PACKET, on_packet)
        
        client.start()
        time.sleep(10)
        client.stop()
        return
    
    main()

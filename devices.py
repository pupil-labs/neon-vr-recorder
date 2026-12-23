import numpy as np
import cv2
import os
import json
import urllib.request

class Headset:
    calibration_dtype = np.dtype([
        ("extrinsics_affine_matrix", "(4,4)d"),
        ("camera_matrix", "(3,3)d"),
        ("offset_x", "<f8"),
        ("offset_y", "<f8"),
        ("remap_distance", "<f8"),
    ])

    def __init__(self, scale, calib_path = f"data/headset.json"):
        self.remap_distance = 1.5  # metres, zero for rotation only
        self.calib = None
        with open(calib_path, 'r') as calib_file:
            self.calib = json.load(calib_file)
        
        res = self.calib["resolution"]
        self.img_size = (res[0] // 2, res[1])
        self.inverted_stereo = self.calib["invertedStereo"]
        cres = self.calib["calibResolution"]
        self.target_img_size = (int(cres[0] * scale * 0.5), int(cres[1] * scale))
        scaling_mat = np.array([
            [scale, 1, scale, scale],
            [1, scale, scale, scale],
            [1, 1, 1, scale]
        ])
        
        self.P = (
            np.multiply(self.calib["P1"], scaling_mat),
            np.multiply(self.calib["P2"], scaling_mat)
        )
        self.affine = np.array([self.calib["neonToHeadsetAffine"]] * 2, dtype=float)
        half_baseline = np.linalg.norm(self.calib["T"]) * 0.5
        self.affine[0, 0, 3] += half_baseline
        self.affine[1, 0, 3] -= half_baseline
        
        self.maps = tuple(
            cv2.initUndistortRectifyMap(
                np.multiply(self.calib[f"{side}CameraMatrix"], scaling_mat[:3,:3]),
                np.array(self.calib[f"{side}DistCoeffs"]),
                np.array(self.calib[f"R{i+1}"]),
                self.P[i],
                self.target_img_size,
                cv2.CV_16SC2
            ) for i, side in enumerate(("left", "right"))
        )
        return
    
    def unwrap(self, frame, side):
        imgremap = cv2.remap(frame, self.maps[side][0], self.maps[side][1], cv2.INTER_LINEAR)
        return imgremap
        
    def wrap(self, dir_vec, side):
        affine = self.affine[side]
        if self.remap_distance == 0.0:
            point = affine[:3, :3] @ dir_vec
        else:
            point = affine[:3, :3] @ (dir_vec * self.remap_distance) + affine[:3, 3]
        return (self.P[side][:3, :3] @ (point / point[2]))[:2]

    def create_calibration(self, affine_matrix, camera_matrix, offset=(0, 0)):
        data = np.zeros(1, dtype=self.calibration_dtype)
        data["extrinsics_affine_matrix"][0] = affine_matrix
        data["camera_matrix"][0] = camera_matrix
        data["offset_x"][0], data["offset_y"][0] = offset
        data["remap_distance"][0] = self.remap_distance
        return data

    def save_calibration(self, path, side, offset=(0, 0)):
        """Save gaze offsets as fractions of scene width and height."""
        camera_matrix = self.P[side][:3, :3]
        data = self.create_calibration(self.affine[side], camera_matrix, offset)
        data.tofile(path)

    def load_offset(self, path):
        if not os.path.isfile(path) or os.path.getsize(path) != self.calibration_dtype.itemsize:
            return (0.0, 0.0)
        data = np.fromfile(path, dtype=self.calibration_dtype, count=1)[0]
        return data["offset_x"], data["offset_y"]

class Neon:
    def __init__(self, ip, port):
        self.ip = ip
        self.port = port

        calib_path = f"data/{self.get_module_serial()}.bin"
        if os.path.exists(calib_path) is False:
            self.download_intrinsics(calib_path)
        self.intrinsics = self.read_intrinsics(calib_path)

    def get_gaze_dir(self, gaze):
        cm = self.intrinsics["scene_camera_matrix"][0]
        dcs = self.intrinsics["scene_distortion_coefficients"][0]
        points_mat = np.array((((gaze.x, gaze.y),),), dtype=np.float32)
        gaze_dir = cv2.undistortPoints(points_mat, cm, dcs).ravel()
        return np.append(gaze_dir, 1)
        
    def get_module_serial(self):
        response = urllib.request.urlopen(f"http://{self.ip}:{self.port}/api/status")
        parsed = json.load(response)
        for result in parsed["result"]:
            if result["model"] == "Hardware":
                return result["data"]["module_serial"]
        return None
        
    def download_intrinsics(self, path):
        with urllib.request.urlopen(f"http://{self.ip}:{self.port}/calibration.bin") as f_source:
            with open(path, "wb") as f_dest:
                f_dest.write(f_source.read())
        return

    @staticmethod
    def read_intrinsics(path):
        return np.fromfile(
            path,
            np.dtype(
                [
                    ("version", "u1"),
                    ("serial", "6S"),
                    ("scene_camera_matrix", "(3,3)d"),
                    ("scene_distortion_coefficients", "8d"),
                    ("scene_extrinsics_affine_matrix", "(4,4)d"),
                    ("right_camera_matrix", "(3,3)d"),
                    ("right_distortion_coefficients", "8d"),
                    ("right_extrinsics_affine_matrix", "(4,4)d"),
                    ("left_camera_matrix", "(3,3)d"),
                    ("left_distortion_coefficients", "8d"),
                    ("left_extrinsics_affine_matrix", "(4,4)d"),
                    ("crc", "u4"),
                ]
            )
        )
        
if __name__ == "__main__":
    headset = Headset(1)
    headset.save_calibration("gaze_remap_calibration.bin", 0)
    #print(headset.wrap(np.array((0, 0, 1)), 0))
    #neon = Neon("192.168.1.27", 8080)
    #from types import SimpleNamespace
    #print(neon.get_gaze_dir(SimpleNamespace(x=400,y=400)))

"""IMU 구간이 '실제로 마법봉을 움직인 것'인지 검사 (유령 눌림·빈 샘플 걸러내기).

seg: (N, 6) = ax ay az [g], gx gy gz [도/초]
"""
import numpy as np

import config


def motion_stats(seg):
    a = np.asarray(seg, dtype=np.float32)
    if a.ndim != 2 or a.shape[0] < 2 or a.shape[1] < 6:
        return 0.0, 0.0
    gyro_peak = float(np.linalg.norm(a[:, 3:6], axis=1).max())
    acc_std = float(np.linalg.norm(a[:, 0:3], axis=1).std())
    return gyro_peak, acc_std


def is_real_motion(seg):
    """(움직임 있음 여부, 각속도 최댓값, 가속도 표준편차)"""
    g, s = motion_stats(seg)
    return (g >= config.MOTION_GYRO_PEAK or s >= config.MOTION_ACC_STD), g, s

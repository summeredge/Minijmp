"""DataFrame 和元数据的来源快照标识。"""
import hashlib
import json

import numpy as np


def snapshot_id(frame, metadata):
    """输入快照摘要：任何响应、设定或映射变化都会改变它。"""
    digest = hashlib.sha256()
    structure = {
        "columns": [(type(column).__name__, repr(column)) for column in frame.columns],
        "dtypes": [str(dtype) for dtype in frame.dtypes],
    }
    digest.update(json.dumps(structure, sort_keys=True, separators=(",", ":")).encode())
    import pandas as pd
    digest.update(pd.util.hash_pandas_object(frame, index=True).to_numpy(
        dtype=np.uint64).tobytes())
    digest.update(json.dumps(metadata, sort_keys=True, separators=(",", ":"),
                             allow_nan=False).encode())
    return digest.hexdigest()[:16]

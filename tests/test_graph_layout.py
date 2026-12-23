"""Graph layout geometry, project archive and real Tk/Windows clipboard workflow."""

from io import BytesIO
import json
import os
import time
from unittest.mock import Mock
import zipfile

import pandas as pd
from PIL import Image, ImageGrab
import pytest

from graph_layout import (copy_page, export_page, geometry, move_graph, new_layout, recommended_grid,
                          render_page, resize_grid)
from worksheet_io import read_project_file, write_project_file


def graph(color="red"):
    with BytesIO() as stream:
        Image.new("RGB", (90, 45), color).save(stream, format="PNG")
        return dict(name=color, source="旧工作表", analysis="测试图形", png=stream.getvalue())


def test_grid_render_and_export(tmp_path):
    red, blue = graph(), graph("blue")
    layout = dict(new_layout(), cells={0: red, 3: blue})
    move_graph(layout["cells"], 0, 3)
    assert layout["cells"] == {0: blue, 3: red}
    with pytest.raises(ValueError, match="无法保留"):
        resize_grid(layout, 1, 4)
    assert resize_grid(layout, 2, 3)["cells"] == {0: blue, 4: red}
    assert recommended_grid(3, 297, 210) == (2, 2)
    assert recommended_grid(6, 210, 297) == (3, 2)
    assert len(geometry(layout)) == 4

    for dpi in (50, 300):
        image, boxes = render_page(layout, dpi)
        left, top, right, bottom = boxes[0]
        assert image.getpixel((left, top)) == (255, 255, 255)
        assert image.getpixel(((left + right) // 2, (top + bottom) // 2)) == (0, 0, 255)
        from PIL import ImageChops
        bounds = ImageChops.difference(image.crop(boxes[0]), Image.new(
            "RGB", (right - left, bottom - top), "white")).getbbox()
        assert bounds[2] - bounds[0] == pytest.approx((bounds[3] - bounds[1]) * 2, abs=1)

    png, pdf = tmp_path / "layout.png", tmp_path / "layout.pdf"
    export_page(layout, 150, png)
    export_page(layout, 150, pdf)
    with Image.open(png) as image:
        assert image.size == (1754, 1240)
        assert image.info["dpi"] == pytest.approx((150, 150), abs=.013)
    assert pdf.read_bytes().startswith(b"%PDF-")
    assert b"/MediaBox [ 0 0 841.92 595.2 ]" in pdf.read_bytes()


def test_project_versions_and_layout_budget(tmp_path, monkeypatch):
    from worksheet_core import import_limits

    path = tmp_path / "worksheets.dexpl"
    frame = pd.DataFrame({"data": [1, 2]})
    data = {"留存工作表": {"table": frame}, "meta": {"active": "留存工作表"}}
    for version in (1, 2, 3):
        if version == 2:
            frame = pd.DataFrame({"data": [1, "坏值"]})
            data["留存工作表"]["table"] = frame
        if version == 3:
            red = graph()
            data["meta"]["layouts"] = [
                dict(new_layout(), name="一", cells={0: red, 2: red}),
                dict(new_layout(), name="二", cells={1: graph("blue")}),
            ]
        write_project_file(path, data)
        with zipfile.ZipFile(path) as archive:
            manifest = json.loads(archive.read("manifest.json"))
            assert manifest["version"] == version
            if version == 3:
                assert sum(name.endswith(".png") for name in archive.namelist()) == 2
                total = sum(member.file_size for member in archive.infolist())
        loaded = read_project_file(path)
        pd.testing.assert_frame_equal(loaded["留存工作表"]["table"], frame)
        assert loaded["meta"].get("layouts") == data["meta"].get("layouts")

    original = path.read_bytes()
    monkeypatch.setattr(import_limits, "MAX_EXPANDED_BYTES", total - 1)
    with pytest.raises(ValueError, match="资源上限"):
        write_project_file(path, data)
    assert path.read_bytes() == original

# -*- coding: utf-8 -*-
"""连着打开的 KiCad 编辑器（官方的进程间接口）：读板子、选中器件并放大。没装 kipy 或没开接口就当没连"""

from __future__ import annotations

import os

ZOOM = "common.Control.zoomFitSelection"


class Bridge:
    def __init__(self, kicad):
        self.kicad = kicad

    def _board(self):
        return self.kicad.get_board()

    def path(self):
        try:
            b = self._board()
            folder = getattr(b.get_project(), "path", "") or ""
            return os.path.join(folder, b.document.board_filename)
        except Exception:  # noqa: BLE001 —— 没打开板子
            return None

    def model(self):
        from wqeda.readers import kicad_ipc

        return kicad_ipc.read(self._board())

    def select(self, refs):
        b = self._board()
        fps = {f.reference_field.text.value: f for f in b.get_footprints()}
        hit = [r for r in refs if r in fps]
        if not hit:
            return {"selected": []}
        b.clear_selection()
        b.add_to_selection([fps[r] for r in hit])
        try:
            self.kicad.run_action(ZOOM)
        except Exception:  # noqa: BLE001 —— 放大不了也已经选中了
            pass
        return {"selected": hit}


def connect():
    try:
        from kipy import KiCad

        k = KiCad()
        k.get_version()
        return Bridge(k)
    except Exception:  # noqa: BLE001 —— 没开 KiCad、没开接口、没装库
        return None

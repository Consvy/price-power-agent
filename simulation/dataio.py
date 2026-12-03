"""数据读取层：统一从 simulation/data/ 加载 JSON，避免各模块各自 open。"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")


def _load(name: str) -> Dict[str, Any]:
    path = os.path.join(DATA_DIR, name)
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def load_products() -> List[Dict[str, Any]]:
    return _load("products.json")["items"]


def load_product(item_id: str) -> Dict[str, Any]:
    for p in load_products():
        if p["item_id"] == item_id:
            return p
    raise KeyError("未找到商品 %s" % item_id)


def load_users() -> List[Dict[str, Any]]:
    return _load("users.json")["segments"]


def load_ledger() -> Dict[str, List[Dict[str, str]]]:
    return _load("reflux_ledger.json")["records"]


def load_baseline() -> Dict[str, Any]:
    return _load("baseline.json")


def load_eval_cases() -> List[Dict[str, Any]]:
    path = os.path.join(DATA_DIR, "..", "..", "evaluation", "cases.json")
    path = os.path.normpath(path)
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)["cases"]

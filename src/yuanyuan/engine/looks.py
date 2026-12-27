"""Curated outfits and local favorites, independent of the worn outfit."""
from dataclasses import asdict

from .clothes import BODY
from .outfit import DYES, HEAD, NECK, RIG, Outfit

FAVORITES = f"looks.v1.{RIG}"
LOOKS = {
    "harbor": ("港湾来信", Outfit("cap", "scarf", "berry", "sailor", "lake"), "#e7f1fa"),
    "meadow": ("雏菊漫步", Outfit("daisy", "bell", "honey", "denim", "pine"), "#edf4de"),
    "pudding": ("焦糖布丁", Outfit("bow", "tie", "berry", "knit", "honey"), "#fcebd7"),
    "lilac": ("紫藤茶会", Outfit("cap", "tie", "grape", "knit", "grape"), "#f1eafa"),
    "moon": ("星河晚安", Outfit("bow", "", "grape", "moon", "lake"), "#e6edff"),
    "heart": ("草莓甜心", Outfit("daisy", "", "honey", "heart", "berry"), "#ffe6eb"),
}
SLOTS = dict(head=HEAD, neck=NECK, dye=DYES, body=BODY, fabric=DYES)


def describe(outfit):
    pieces = [DYES[outfit.fabric][0] + BODY[outfit.body]] if outfit.body else []
    if outfit.head or outfit.neck:
        pieces.append(DYES[outfit.dye][0] + HEAD[outfit.head] if outfit.head
                      else DYES[outfit.dye][0] + NECK[outfit.neck])
        if outfit.head and outfit.neck:
            pieces.append(NECK[outfit.neck])
    return " · ".join(pieces) or "原装"


def favorites(rows):
    if not isinstance(rows, list):
        raise ValueError("收藏格式异常")
    result = []
    for row in rows:
        if isinstance(row, dict) and all(isinstance(row.get(k), str) and row[k] in choices
                                         for k, choices in SLOTS.items()):
            outfit = Outfit(**{k: row[k] for k in SLOTS})
            if outfit not in result:
                result.append(outfit)
    return result


def change_favorite(save, outfit, remove=False):
    with save.edit_list(FAVORITES) as changes:
        rows = changes[FAVORITES]
        if remove:
            rows[:] = [row for row in rows if favorites([row]) != [outfit]]
        elif outfit not in favorites(rows):
            rows.insert(0, asdict(outfit))
        return favorites(rows)

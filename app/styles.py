"""预设风格。查询词使用英文，Unsplash 的检索结果会更准确。"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class StylePreset:
    id: str
    label: str
    query: str
    hint: str = ""


STYLE_PRESETS: tuple[StylePreset, ...] = (
    StylePreset("nature", "自然风光", "nature landscape", "湖泊、原野与远方"),
    StylePreset("mountains", "山川", "mountain landscape", "雪山、峡谷与山脊"),
    StylePreset("ocean", "海洋", "ocean waves", "海岸、浪花与深蓝"),
    StylePreset("forest", "森林", "forest mist", "林间光影与雾气"),
    StylePreset("city", "城市", "city skyline", "天际线与街道"),
    StylePreset("architecture", "建筑", "modern architecture minimal", "几何与空间"),
    StylePreset("minimal", "极简", "minimal wallpaper", "留白与秩序"),
    StylePreset("abstract", "抽象", "abstract gradient art", "色彩与形态"),
    StylePreset("space", "星空", "space galaxy stars", "银河与深空"),
    StylePreset("night", "夜景", "night city lights", "灯火与长曝光"),
    StylePreset("texture", "纹理", "texture pattern", "材质与细节"),
    StylePreset("travel", "旅行", "travel landscape", "路上的风景"),
    StylePreset("flowers", "花卉", "flowers macro", "花与微距"),
    StylePreset("wildlife", "动物", "wildlife animals", "自然中的生命"),
    StylePreset("autumn", "秋色", "autumn landscape", "金色与落叶"),
    StylePreset("desert", "沙漠", "desert dunes", "沙丘与荒原"),
)

STYLE_BY_ID = {style.id: style for style in STYLE_PRESETS}
DEFAULT_STYLES = ("nature",)

RESOLUTION_PRESETS: tuple[tuple[str, int, int], ...] = (
    ("4K UHD", 3840, 2160),
    ("2K QHD", 2560, 1440),
    ("1080p", 1920, 1080),
    ("超宽屏", 3440, 1440),
    ("5K", 5120, 2880),
)

INTERVAL_LABELS = {
    "hourly": "每小时",
    "daily": "每天",
    "weekly": "每周",
    "monthly": "每月",
}

INTERVAL_HINTS = {
    "hourly": "每小时为你换一幅新的风景",
    "daily": "每天在同一时间焕新桌面",
    "weekly": "每周更换一次，常看常新",
    "monthly": "每月更换一次，慢慢欣赏",
}

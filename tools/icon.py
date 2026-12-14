"""Render the native app icon at all Windows shell sizes."""
from pathlib import Path
from PIL import Image, ImageDraw

root = Path(__file__).resolve().parents[1]
out = root / "assets" / "LitePDF.ico"
out.parent.mkdir(exist_ok=True)
icon = Image.new("RGBA", (256, 256))
g = ImageDraw.Draw(icon)
g.rounded_rectangle((4, 4, 252, 252), radius=56, fill="#174DBA")
g.polygon([(57, 39), (143, 39), (193, 89), (193, 215), (57, 215)], fill="white")
g.polygon([(143, 39), (143, 89), (193, 89)], fill="#A6C9FF")
for y, end in [(104, 144), (130, 123), (156, 103)]:
    g.rounded_rectangle((77, y, end, y+10), radius=4, fill="#174DBA")
g.line([(121, 198), (210, 109)], fill="#102E69", width=48)
g.line([(121, 198), (210, 109)], fill="#44E1CB", width=30)
g.polygon([(103, 215), (110, 187), (132, 209)], fill="#102E69")
icon.save(out, sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])

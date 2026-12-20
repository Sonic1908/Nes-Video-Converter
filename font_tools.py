from pathlib import Path
import re

def generate_font(header, output):
    text=Path(header).read_text(encoding="utf-8",errors="replace")
    rows=re.findall(r"\{((?:\s*0x[0-9a-fA-F]+,\s*){7}\s*0x[0-9a-fA-F]+)\s*\}",text)
    if len(rows)<128: raise ValueError("Expected 128 ASCII glyphs.")
    def reverse_bits(i): return int(f"{i:08b}"[::-1],2)
    data=b"".join(bytes(reverse_bits(int(x.strip(),16)) for x in row.split(","))+bytes(8) for row in rows[32:128])
    Path(output).write_bytes(data)
    return data

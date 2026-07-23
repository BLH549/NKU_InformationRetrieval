"""Rough Chinese word count for the LaTeX document."""
import re

with open("D:/PythonCode/IR/hw3/main.tex", "r", encoding="utf-8") as f:
    text = f.read()

start = text.find("\\begin{document}")
end = text.find("\\end{document}")
body = text[start:end]

# Strip LaTeX commands
body = re.sub(r"\\[a-zA-Z]+(\[.*?\])?\{.*?\}", " ", body)
body = re.sub(r"\\[a-zA-Z]+", " ", body)
body = re.sub(r"[{}&$#%_]", " ", body)

cn = len(re.findall(r"[一-鿿]", body))
en = len(re.findall(r"[a-zA-Z]+", body))
dg = len(re.findall(r"[0-9]+", body))

print(f"Chinese chars:  {cn}")
print(f"English words:  {en}")
print(f"Digit groups:   {dg}")
print(f"Estimated total (CN + EN):        {cn + en}")
print(f"Estimated total (CN + EN*1.5):    {cn + int(en * 1.5):.0f}")
print(f"Estimated total (all combined):   {cn + en + dg}")

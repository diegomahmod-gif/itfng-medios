# Uso (PC): python render_all.py  -> lee planning.json, voces en guiones/voz/<slug>/NN.wav, escribe sortie/ITFNG_<fecha>_<slug>.mp4
import json, os, subprocess, sys
H = os.path.dirname(os.path.abspath(__file__)); os.makedirs(os.path.join(H, "sortie"), exist_ok=True)
for p in json.load(open(os.path.join(H, "planning.json"))):
    g = os.path.join(H, "guiones", p["slug"] + ".json"); v = os.path.join(H, "guiones", "voz", p["slug"])
    if not (os.path.isdir(v) and len([f for f in os.listdir(v) if f.endswith(".wav")]) >= 4):
        print("SIN VOZ, salto", p["slug"]); continue
    out = os.path.join(H, "sortie", f"ITFNG_{p['date']}_{p['slug']}.mp4")
    if os.path.exists(out): continue
    subprocess.run([sys.executable, "-I", os.path.join(H, "motor", "reel.py"), g, out], check=True)

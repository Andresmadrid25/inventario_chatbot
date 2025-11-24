import os
import time
import random
from flask import Flask, request, jsonify, render_template, send_from_directory, url_for
from flask_sqlalchemy import SQLAlchemy
from gtts import gTTS

BASE_DIR = r"c:\Users\USUARIO\OneDrive\Documentos\Nov25"
DB_PATH = os.path.join(BASE_DIR, "products.db")
TTS_DIR = os.path.join(BASE_DIR, "static", "tts")
os.makedirs(TTS_DIR, exist_ok=True)

app = Flask(__name__, static_folder=os.path.join(BASE_DIR, "static"), template_folder=os.path.join(BASE_DIR, "templates"))
app.config['SQLALCHEMY_DATABASE_URI'] = f"sqlite:///{DB_PATH}"
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)

class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), unique=True, nullable=False)
    wholesale_price = db.Column(db.Float, nullable=False)
    retail_price = db.Column(db.Float, nullable=False)

    def to_dict(self):
        return {"id": self.id, "name": self.name, "wholesale_price": self.wholesale_price, "retail_price": self.retail_price}

# Inicializar DB
with app.app_context():
    db.create_all()

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/init_products", methods=["POST"])
def init_products():
    # Crea 12 productos de ejemplo si no existen
    sample = [
        ("Manzana", 400, 700),
        ("Banana", 200, 350),
        ("Leche", 1200, 1700),
        ("Pan", 300, 500),
        ("Arroz 1kg", 1800, 2400),
        ("Aceite", 4000, 6000),
        ("Huevos 12", 2500, 3500),
        ("Azúcar", 900, 1300),
        ("Café", 8000, 12000),
        ("Galletas", 1500, 2200),
        ("Queso", 7000, 9500),
        ("Yogur", 800, 1200),
    ]
    created = []
    for name, wprice, rprice in sample:
        if not Product.query.filter_by(name=name).first():
            p = Product(name=name, wholesale_price=wprice, retail_price=rprice)
            db.session.add(p)
            created.append(name)
    db.session.commit()
    return jsonify({"status": "ok", "created": created})

@app.route("/products", methods=["GET"])
def list_products():
    prods = Product.query.all()
    return jsonify([p.to_dict() for p in prods])

@app.route("/add_product", methods=["POST"])
def add_product():
    data = request.json or {}
    name = data.get("name")
    w = data.get("wholesale_price", 0)
    r = data.get("retail_price", 0)
    if not name:
        return jsonify({"error": "name required"}), 400
    if Product.query.filter_by(name=name).first():
        return jsonify({"error": "product exists"}), 400
    p = Product(name=name, wholesale_price=float(w), retail_price=float(r))
    db.session.add(p)
    db.session.commit()
    return jsonify(p.to_dict()), 201

def make_tts(text):
    ts = int(time.time()*1000)
    fname = f"tts_{ts}.mp3"
    fpath = os.path.join(TTS_DIR, fname)
    tts = gTTS(text=text, lang="es")
    tts.save(fpath)
    # URL para servir desde static folder
    rel_url = url_for('static', filename=f"tts/{fname}")
    return rel_url

@app.route("/ask_price", methods=["POST"])
def ask_price():
    data = request.json or {}
    name = data.get("name", "").strip()
    if not name:
        return jsonify({"error": "name required"}), 400
    p = Product.query.filter(Product.name.ilike(f"%{name}%")).first()
    if not p:
        text = f"No encontré el producto «{name}»."
        audio = make_tts(text)
        return jsonify({"text": text, "audio_url": audio}), 404
    text = f"El precio de venta de {p.name} es {int(p.retail_price)} pesos. Precio mayorista {int(p.wholesale_price)} pesos."
    audio = make_tts(text)
    return jsonify({"text": text, "audio_url": audio, "product": p.to_dict()})

@app.route("/generate_promotion", methods=["POST"])
def generate_promotion():
    data = request.json or {}
    ids = data.get("ids")  # optional list of product ids
    prods = []
    if ids and isinstance(ids, list) and len(ids) >= 10:
        prods = Product.query.filter(Product.id.in_(ids)).limit(10).all()
    else:
        allp = Product.query.all()
        if len(allp) < 10:
            return jsonify({"error": "Se necesitan al menos 10 productos en la base de datos"}), 400
        prods = random.sample(allp, 10)
    # Ajustar precios para que la suma de precios de venta sea 100000
    total_original = sum(p.retail_price for p in prods)
    if total_original <= 0:
        return jsonify({"error": "Precios inválidos"}), 400
    target = 100000.0
    promoted = []
    for p in prods:
        # proporcional
        new_price = (p.retail_price / total_original) * target
        promoted.append({"id": p.id, "name": p.name, "original_retail": p.retail_price, "promoted_price": round(new_price, 2)})
    text_lines = [f"Promoción: 10 productos por {int(target)} pesos. Subtotal original {int(total_original)}." ]
    for pp in promoted:
        text_lines.append(f"{pp['name']}: {int(pp['promoted_price'])} pesos")
    text = " ".join(text_lines[:8])  # mantener respuesta corta
    audio = make_tts(text)
    return jsonify({"text": "Promoción creada. Revisa los detalles.", "audio_url": audio, "promotion": {"total": target, "items": promoted}})

if __name__ == "__main__":
    app.run(debug=True)

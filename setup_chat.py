"""Download the local question-answering model for Ask your library."""
from chat import CHAT_ROOT
from setup_semantic import download, setup as setup_semantic

SOURCE = "https://huggingface.co/onnx-community/tinyroberta-squad2-ONNX/resolve"
REVISION = "7c9f69b7e6228375169a4553bcfa6639152e3a69"
TOKENIZER_SHA256 = "7b62d797c95d1563d3467f48daad0eca3e150f2d587e7e687b557c9ef1b25473"
MODEL_SHA256 = "4db70e7a019e32bf652fb9d30a5c24d18b6949fae2f1dd00d9fe6d43052b77cd"


if __name__ == "__main__":
    setup_semantic()
    CHAT_ROOT.mkdir(parents=True, exist_ok=True)
    download(CHAT_ROOT / "model.onnx", f"{SOURCE}/main/onnx/model_quantized.onnx?download=true", MODEL_SHA256)
    download(CHAT_ROOT / "tokenizer.json", f"{SOURCE}/{REVISION}/tokenizer.json?download=true", TOKENIZER_SHA256)
    print("Ask your library is ready. Restart SaveSense to enable it.")

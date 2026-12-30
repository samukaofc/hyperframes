#!/usr/bin/env bash
# uso: preparar_ambiente.sh PASTA  -> cria PASTA/env (python) e PASTA/modelos (~1,4 GB)
# Só usa GitHub, conda-forge e PyPI (liberados na rede padrão das sessões na nuvem).
set -euo pipefail
D="$1"; mkdir -p "$D/modelos"
baixa() { [ -s "$2" ] || { curl -fsSL --retry 3 -o "$2.tmp" "$1" && mv "$2.tmp" "$2"; }; }
R=https://github.com/danielgatis/rembg/releases/download/v0.0.0
baixa $R/BiRefNet-portrait-epoch_150.onnx "$D/modelos/BiRefNet-portrait-epoch_150.onnx" &
baixa $R/isnet-general-use.onnx "$D/modelos/isnet-general-use.onnx" &
baixa https://github.com/Sanster/models/releases/download/add_big_lama/big-lama.pt "$D/modelos/big-lama.pt" &
baixa https://github.com/mamba-org/micromamba-releases/releases/latest/download/micromamba-linux-64 "$D/micromamba"
chmod +x "$D/micromamba"
if [ ! -x "$D/env/bin/python" ]; then
  MAMBA_ROOT_PREFIX="$D/mm" "$D/micromamba" create -y -q -p "$D/env" --override-channels -c conda-forge \
    python=3.12 pip "pytorch=*=cpu*" numpy
fi
"$D/env/bin/python" -m pip install -q --root-user-action ignore opencv-python-headless onnxruntime
wait
ls "$D/modelos"; "$D/env/bin/python" -c "import cv2, onnxruntime, torch; print('ambiente ok')"

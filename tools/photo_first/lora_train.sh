#!/bin/bash
# Train one character LoRA on gpu-box-4u (run there): lora_train.sh WHO [STEPS] [NAME] (DIM=32 env for rank 32)
# Dataset from tools/photo_first/lora_data.py, rsynced to ~/lora-train/data/<who>/. Output nw_<who>.safetensors straight into
# ComfyUI's loras folder. NoobAI-XL v-pred base, UNet only, rank 16; ComfyUI is told to free the GPU first.
set -e
WHO=$1; STEPS=${2:-1200}; NAME=${3:-nw_$WHO}; DIM=${DIM:-16}
cd ~/lora-train
curl -s -X POST localhost:8188/free -H 'Content-Type: application/json' -d '{"unload_models":true,"free_memory":true}' >/dev/null || true
mkdir -p ds/$WHO && rm -rf ds/$WHO/* && mkdir -p ds/$WHO/10_char && cp data/$WHO/* ds/$WHO/10_char/
# FACE_REPEATS=5: close-ups (portrait, expressions, head angles, head crops) count half as much as body pictures.
# They are near-identical edits of one head and about 60% of a set; research 2026-12-05 suggests about a third.
if [ -n "$FACE_REPEATS" ] && [ "$FACE_REPEATS" != 10 ]; then
  mkdir -p ds/$WHO/${FACE_REPEATS}_face
  python3 -c 'import json, shutil, sys
d, face = sys.argv[1], sys.argv[2]
for name, key in json.load(open(f"{d}/10_char/manifest.json")).items():
    if any(s in key for s in ("/portrait", "/expressions/", "/head")):
        for ext in (".png", ".txt"):
            shutil.move(f"{d}/10_char/{name[:-4]}{ext}", face)' ds/$WHO ds/$WHO/${FACE_REPEATS}_face
  echo "close-ups at $FACE_REPEATS repeats: $(ls ds/$WHO/${FACE_REPEATS}_face/*.png | wc -l), others at 10: $(ls ds/$WHO/10_char/*.png | wc -l)"
fi
# SCENE_REPEATS=20: the kept scene stills and their head crops count more than the grey sheets (they carry the night light).
if [ -n "$SCENE_REPEATS" ]; then
  mkdir -p ds/$WHO/${SCENE_REPEATS}_scene
  python3 -c 'import glob, json, os, shutil, sys
d, out = sys.argv[1], sys.argv[2]
for name, key in json.load(open(f"{d}/10_char/manifest.json")).items():
    if key.startswith("still/"):
        for ext in (".png", ".txt"):
            for f in glob.glob(f"{d}/*/{name[:-4]}{ext}"):
                if os.path.dirname(f) != out: shutil.move(f, out)' ds/$WHO ds/$WHO/${SCENE_REPEATS}_scene
  echo "scenes at $SCENE_REPEATS repeats: $(ls ds/$WHO/${SCENE_REPEATS}_scene/*.png | wc -l)"
fi
. sd-scripts/.venv/bin/activate
cd sd-scripts
python sdxl_train_network.py \
  --pretrained_model_name_or_path ~/anvil-deploy/stack/data/comfyui/basedir/models/checkpoints/NoobAI-XL-Vpred-v1.0.safetensors \
  --train_data_dir ~/lora-train/ds/$WHO --caption_extension .txt \
  --output_dir ~/anvil-deploy/stack/data/comfyui/basedir/models/loras --output_name $NAME \
  --resolution 1024,1024 --enable_bucket --min_bucket_reso 512 --max_bucket_reso 1536 \
  --network_module networks.lora --network_dim $DIM --network_alpha $((DIM / 2)) --network_train_unet_only \
  --learning_rate 1e-4 --optimizer_type AdamW8bit --lr_scheduler cosine --lr_warmup_steps 50 \
  --max_train_steps $STEPS --train_batch_size 1 --save_every_n_steps 400 \
  --mixed_precision bf16 --save_precision fp16 --gradient_checkpointing --sdpa \
  --cache_latents --cache_latents_to_disk --cache_text_encoder_outputs \
  --v_parameterization --zero_terminal_snr --min_snr_gamma 5 \
  --seed 7 --max_data_loader_n_workers 2
chmod 644 ~/anvil-deploy/stack/data/comfyui/basedir/models/loras/nw_*

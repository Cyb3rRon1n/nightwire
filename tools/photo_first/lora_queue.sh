#!/bin/bash
# Train several character LoRAs one after another on gpu-box-4u, cooling the GPU to 62C between runs (GPU-gentle rule).
cd ~/lora-train
for w in "$@"; do
  while [ "$(nvidia-smi --query-gpu=temperature.gpu --format=csv,noheader)" -gt 62 ]; do sleep 15; done
  ./lora_train.sh "$w" > "train-$w.log" 2>&1 && echo "done $w" || echo "FAILED $w"
  sleep 45
done

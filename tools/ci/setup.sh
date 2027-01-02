#!/bin/bash
# Prepares a GitHub machine: Godot, and the folder name the tools expect.
set -e
sudo mkdir -p /home/claude/tools; sudo chown -R "$USER" /home/claude; ln -sfn "$GITHUB_WORKSPACE" /home/claude/game
cd /home/claude/tools
if [ ! -x godot ]; then
  curl -fsSL -o g.zip https://github.com/godotengine/godot/releases/download/4.7-stable/Godot_v4.7-stable_linux.x86_64.zip
  unzip -q g.zip; mv Godot_v4.7-stable_linux.x86_64 godot; chmod +x godot; rm g.zip
fi
./godot --version

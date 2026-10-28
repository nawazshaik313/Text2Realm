#!/usr/bin/env python3
"""Add the interactive quiz player to a video that is already rendered (new renders get it automatically).

  python quiz_player.py output/<run-folder>      -> output/<run-folder>/player.html
"""
from text2video.interactive import main

if __name__ == "__main__":
    main()

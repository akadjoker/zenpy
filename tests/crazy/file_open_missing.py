try:
    open("/nonexistent_dir_zen/x.txt")
except (FileNotFoundError, OSError, IOError) as e:
    print("missing")

for m in ["q", "rw+x", "", "rr"]:
    try:
        open("/tmp/zen_crazy_mode.txt", m)
        print("opened", m)
    except (ValueError, OSError):
        print("ValueError")

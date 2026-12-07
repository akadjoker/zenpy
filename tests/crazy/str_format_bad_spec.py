for spec in ["{:q}", "{:,,}", "{:<<<}", "{:.}", "{:-.-}", "{0:{1}}"]:
    try:
        r = spec.format(5)
        print(repr(r))
    except (ValueError, IndexError, KeyError) as e:
        print(type(e).__name__)

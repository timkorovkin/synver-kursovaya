from . import go_gen, promela_gen, python_gen

GENERATORS = {"python": python_gen.generate, "go": go_gen.generate, "promela": promela_gen.generate}


def generate(source, lang):
    if lang not in GENERATORS:
        raise ValueError(f"неизвестный язык {lang!r}")
    return GENERATORS[lang](source)

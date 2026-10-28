"""Audience presets and subject-specific guidance so every level and subject gets the right depth and visuals."""

AUDIENCES = {
    "primary": dict(
        label="Primary school (Class 1-5)", duration=35, quiz=True,
        guide="Children aged 6-10. Very simple words, short sentences, friendly and playful tone. "
              "Use everyday examples (home, school, food, animals, cricket). No formulas. Use a character in most scenes."),
    "school": dict(
        label="Middle school (Class 6-8)", duration=45, quiz=True,
        guide="Students aged 11-14 (NCERT Class 6-8 level). Simple language, real-life examples, define every new term once. "
              "Use simple formulas only if the topic needs them."),
    "cbse10": dict(
        label="CBSE / State board Class 10", duration=60, quiz=True,
        guide="Class 10 board-exam students (CBSE/NCERT syllabus). Use correct NCERT terminology and definitions. "
              "For science/maths: state the law or definition, show the formula with SI units, and include ONE short worked "
              "numerical example where relevant. Mention one point that is commonly asked in board exams."),
    "pu": dict(
        label="PU / Class 11-12 (PUC, CBSE 11-12)", duration=75, quiz=True,
        guide="Pre-University / Class 11-12 students (Karnataka PUC, CBSE 11-12) preparing for boards and JEE/NEET/KCET. "
              "Go deeper: key derivation steps, formulas with units, graphs, and one solved problem. Keep explanations rigorous but clear."),
    "be": dict(
        label="B.E. / B.Tech engineering", duration=75, quiz=False,
        guide="Engineering undergraduates (B.E./B.Tech, e.g. VTU). Use precise technical terminology, equations, block diagrams, "
              "algorithms or short code where relevant, complexity/units, and one real engineering application. Assume Class 12 maths."),
    "college": dict(
        label="College / degree (B.Sc, BCA, B.Com ...)", duration=60, quiz=False,
        guide="Undergraduate students. Clear explanations with correct terminology, examples and one application."),
    "general": dict(
        label="General audience", duration=45, quiz=False,
        guide="Curious adults with no special background. Plain language, relatable examples, no jargon without explanation."),
}

ALIASES = {"class10": "cbse10", "10th": "cbse10", "sslc": "cbse10", "cbse": "cbse10", "class_10": "cbse10",
           "puc": "pu", "class12": "pu", "class11": "pu", "12th": "pu", "11th": "pu", "pre_university": "pu",
           "btech": "be", "engineering": "be", "b.e": "be", "be_students": "be", "vtu": "be",
           "kids": "primary", "children": "primary", "middle": "school", "class8": "school", "degree": "college",
           "students": "general", "public": "general"}

SUBJECTS = ["maths", "physics", "chemistry", "biology", "computer_science", "electrical", "electronics", "mechanical",
            "civil", "ai_ml", "history", "geography", "economics", "civics", "language", "general"]

SUBJECT_HINTS = {
    "maths": "equation (show steps line by line), graph (plot functions), shape (geometry: triangle, circle, rectangle), table, quiz",
    "physics": "equation (laws with units), graph (motion, V-I graphs), circuit (electricity), arrow (forces), counter, quiz",
    "chemistry": "equation (chemical equations like 2H_2 + O_2 \\rightarrow 2H_2O), icon flask/atom, table (properties), flow (reactions), quiz",
    "biology": "anatomy (realistic labelled heart, lungs, brain, eye, kidney, neuron, animal/plant cell, digestive system, DNA), "
               "flow (processes and cycles), icon (virus, plant), arrow, table, quiz",
    "computer_science": "code (short, correct), flow (algorithm steps), table (complexity/comparison), icons server/database/laptop, network",
    "ai_ml": "network (neural networks, mode forward/backward), graph (loss curves, activation functions), equation, code, flow (pipelines)",
    "electrical": "circuit, equation, graph (V-I, waveforms like sin(x)), table, icon battery/lightning",
    "electronics": "circuit (diode, led, capacitor, resistor), graph (characteristics), equation, flow (block diagram)",
    "mechanical": "equation, graph, icon gear, flow (process/cycle), table, arrow (forces)",
    "civil": "shape, equation, table, flow, icon building",
    "history": "flow (as a timeline of dates/events), icon map_pin/flag/document, character, label",
    "geography": "icon globe/mountain/cloud_rain/sun, flow (cycles), chart, counter",
    "economics": "chart, graph (demand/supply curves with points), table, counter, icon coin/growth",
    "civics": "flow (processes like how a bill becomes law), icon group/document/building, character",
    "language": "text, bullets, character with speech bubbles, table (grammar forms)",
    "general": "icons, character, flow, chart",
}


def resolve(name):
    k = str(name or "general").strip().lower().replace(" ", "_").replace("-", "_")
    k = ALIASES.get(k, k)
    if k in AUDIENCES:
        return k, AUDIENCES[k]
    # free text audience ("class 9 students") -> closest preset by keywords, keep the user's words in the guide
    low = k.replace("_", " ")
    for kw, key in (("10", "cbse10"), ("sslc", "cbse10"), ("puc", "pu"), ("11", "pu"), ("12", "pu"), ("engineer", "be"),
                    ("b.tech", "be"), ("primary", "primary"), ("kid", "primary"), ("6", "school"), ("7", "school"),
                    ("8", "school"), ("9", "cbse10"), ("college", "college")):
        if kw in low:
            p = dict(AUDIENCES[key])
            p["guide"] = f"{name}. " + p["guide"]
            return key, p
    p = dict(AUDIENCES["general"])
    p["guide"] = f"{name}. " + p["guide"]
    return "general", p


def subject_hint(subject):
    return SUBJECT_HINTS.get(str(subject or "general").lower(), SUBJECT_HINTS["general"])

"""
Culvert & Drainage Pipe Size Checker
Educational screening tool using the Rational Method
and Manning's equation. Not a substitute for an engineer.

The user enters a drainage area and a pipe. The site figures out how much
water the pipe has to carry (Rational Method, Q = C * i * A) and how much it
can carry (Manning's equation), then says if the pipe is big enough.
Every check is saved to a history list that can be viewed on its own page.

"""
from drafter import *
from dataclasses import dataclass
from math import pi

# Runoff coefficient (C) for each surface type
SURFACE_C = {"Pavement/roof": 0.90, "Gravel": 0.60, "Residential yard": 0.35,
             "Lawn/grass": 0.20, "Forest/woods": 0.15}

# Manning's roughness (n) for each pipe material
MATERIAL_N = {"Concrete": 0.013, "Corrugated metal": 0.024, "PVC/smooth HDPE": 0.010}

# Standard pipe diameters in inches
STANDARD_SIZES = [12, 15, 18, 24, 30, 36, 42, 48, 60, 72]

ALLOWED_PERCENT_FULL = 80.0  # design to 80% of capacity
MIN_VELOCITY = 2.0   # ft/s, below this sediment can build up
MAX_VELOCITY = 10.0  # ft/s, above this erosion is a risk


@dataclass
class PipeCheck:
    # one saved pipe check, added to State.history each time a pipe is checked
    diameter: float
    material: str
    design_flow: float
    percent_used: float
    verdict: str


@dataclass
class State:
    error: str
    area: float
    surface: str
    c_value: float
    intensity: float
    diameter: float
    slope_percent: float
    material: str
    design_flow: float
    capacity: float
    velocity: float
    percent_used: float
    verdict: str
    warnings: list[str]
    recommended: int
    history: list[PipeCheck]  # all the pipe checks from this session


def new_state() -> State:
    return State("", 0.0, "Pavement/roof", 0.9, 0.0, 0.0, 0.0, "Concrete",
                 0.0, 0.0, 0.0, 0.0, "", [], 0, [])


def to_positive_number(text: str) -> float:
    # Convert text to a positive float, or return -1.0 if invalid
    try:
        value = float(text.strip())
    except ValueError:
        return -1.0
    if value <= 0:
        return -1.0
    return value


def calc_design_flow(c: float, intensity: float, area: float) -> float:
    # Rational Method (Q = C * i * A)
    return c * intensity * area


def calc_area_full(diameter_in: float) -> float:
    # Area of a full circular pipe (sq ft)
    d_ft = diameter_in / 12
    return pi * d_ft ** 2 / 4


def calc_hydraulic_radius(diameter_in: float) -> float:
    # Hydraulic radius of a full circular pipe (ft) = D / 4
    return (diameter_in / 12) / 4


def calc_capacity(diameter_in: float, slope_percent: float, n: float) -> float:
    # Manning's equation, full flow (cfs)
    area = calc_area_full(diameter_in)
    radius = calc_hydraulic_radius(diameter_in)
    slope = slope_percent / 100
    return (1.49 / n) * area * radius ** (2 / 3) * slope ** 0.5


def calc_velocity(capacity: float, diameter_in: float) -> float:
    # Full-flow velocity (ft/s) = Q / A
    return capacity / calc_area_full(diameter_in)


def build_warnings(velocity: float) -> list[str]:
    # Warnings if the velocity is too low or too high
    notes = []
    if velocity < MIN_VELOCITY:
        notes.append("Velocity is low (under 2 ft/s). Sediment may build up in the pipe.")
    if velocity > MAX_VELOCITY:
        notes.append("Velocity is high (over 10 ft/s). Erosion at the outlet is a risk.")
    return notes


def find_recommended_size(design_flow: float, slope_percent: float, n: float) -> int:
    # Smallest diameter that handles the flow, or 0 if none do
    for size in STANDARD_SIZES:
        cap = calc_capacity(size, slope_percent, n)
        if design_flow <= cap * (ALLOWED_PERCENT_FULL / 100):
            return size
    return 0


# pages

@route
def index(state: State) -> Page:
    # Page 1: home page. History button only shows if there are saved checks.
    content = [
        Header("Culvert & Drainage Pipe Size Checker"),
        "Find out whether a drainage pipe or culvert is big enough for the "
        "water that flows to it during a design storm.",
        HorizontalRule(),
        "You will enter details about the area draining to the pipe, then "
        "details about the pipe. The tool calculates the flow the pipe must "
        "carry and compares it to what the pipe can carry.",
        LineBreak(),
        ("Disclaimer: "),
        "This is an educational estimate only. Real culvert design involves "
        "headwater, tailwater, inlet/outlet control, and local regulations. "
        "Always consult a licensed engineer.",
        Button("Start", watershed_page),
    ]
    if len(state.history) > 0:
        content.append(Button("View History", history_page))
    return Page(state, content)


@route
def watershed_page(state: State) -> Page:
    # Page 2: step 1, drainage area info
    content = [
        Header("Step 1: Drainage Area"),
        "Describe the land that drains to the pipe.",
    ]
    if state.error:
        content.append("Error: " + state.error)
    content += [
        LineBreak(),
        "Drainage area (acres):",
        TextBox("area", str(state.area) if state.area > 0 else ""),
        LineBreak(),
        "Main surface type:",
        SelectBox("surface", list(SURFACE_C.keys()), state.surface),
        LineBreak(),
        "Design rainfall intensity (inches per hour). "
        "A 10-year storm is often around 3 to 6 in/hr for short durations:",
        TextBox("intensity", str(state.intensity) if state.intensity > 0 else ""),
        LineBreak(),
        Button("Next", save_watershed),
        Button("Back", index),
    ]
    return Page(state, content)


@route
def save_watershed(state: State, area: str, surface: str, intensity: str) -> Page:
    # Checks the step 1 inputs. Goes back with an error if they are bad,
    # otherwise saves them and moves on to step 2.
    area_value = to_positive_number(area)
    intensity_value = to_positive_number(intensity)

    if area_value < 0:
        state.error = "Drainage area must be a number greater than 0."
        return watershed_page(state)
    if intensity_value < 0:
        state.error = "Rainfall intensity must be a number greater than 0."
        return watershed_page(state)

    state.error = ""
    state.area = area_value
    state.surface = surface
    state.c_value = SURFACE_C[surface]
    state.intensity = intensity_value
    return pipe_page(state)


@route
def pipe_page(state: State) -> Page:
    # Page 3: step 2, pipe info
    content = [
        Header("Step 2: Pipe Details"),
        "Describe the pipe you want to check.",
    ]
    if state.error:
        content.append("Error: " + state.error)
    content += [
        LineBreak(),
        "Pipe diameter (inches):",
        TextBox("diameter", str(state.diameter) if state.diameter > 0 else ""),
        LineBreak(),
        "Pipe slope (percent, e.g. 1 means 1 foot of drop per 100 feet):",
        TextBox("slope", str(state.slope_percent) if state.slope_percent > 0 else ""),
        LineBreak(),
        "Pipe material:",
        SelectBox("material", list(MATERIAL_N.keys()), state.material),
        LineBreak(),
        Button("Check Pipe", calculate),
        Button("Back", watershed_page),
    ]
    return Page(state, content)


@route
def calculate(state: State, diameter: str, slope: str, material: str) -> Page:
    # Checks the step 2 inputs, does the math, picks the verdict, and saves
    # the check to the history list.
    diameter_value = to_positive_number(diameter)
    slope_value = to_positive_number(slope)

    if diameter_value < 0:
        state.error = "Diameter must be a number greater than 0."
        return pipe_page(state)
    if slope_value < 0:
        state.error = "Slope must be a number greater than 0."
        return pipe_page(state)
    if slope_value > 100:
        state.error = "Slope looks too large. Enter a percent between 0 and 100."
        return pipe_page(state)

    state.error = ""
    state.diameter = diameter_value
    state.slope_percent = slope_value
    state.material = material
    n = MATERIAL_N[material]

    state.design_flow = calc_design_flow(state.c_value, state.intensity, state.area)
    state.capacity = calc_capacity(diameter_value, slope_value, n)
    state.velocity = calc_velocity(state.capacity, diameter_value)
    state.percent_used = state.design_flow / state.capacity * 100
    state.warnings = build_warnings(state.velocity)

    if state.percent_used <= ALLOWED_PERCENT_FULL:
        state.verdict = "ADEQUATE"
        state.recommended = 0
    else:
        state.verdict = "UNDERSIZED"
        state.recommended = find_recommended_size(state.design_flow, slope_value, n)

    # save this check to the history
    state.history.append(PipeCheck(diameter_value, material, state.design_flow,
                                   state.percent_used, state.verdict))

    return results_page(state)


@route
def results_page(state: State) -> Page:
    # Page 4: shows the verdict, the numbers, and any recommendation or warnings
    content = [
        Header("Results"),
        Header("Verdict: " + state.verdict, 2),
        HorizontalRule(),
        "What you entered:",
        LineBreak(),
        "Drainage area: " + str(state.area) + " acres",
        LineBreak(),
        "Surface: " + state.surface + " (C = " + str(state.c_value) + ")",
        LineBreak(),
        "Rainfall intensity: " + str(state.intensity) + " in/hr",
        LineBreak(),
        "Pipe: " + str(state.diameter) + " in " + state.material
        + " at " + str(state.slope_percent) + "% slope",
        HorizontalRule(),
        "Calculated:",
        LineBreak(),
        "Design flow: " + str(round(state.design_flow, 2)) + " cfs",
        LineBreak(),
        "Pipe full-flow capacity: " + str(round(state.capacity, 2)) + " cfs",
        LineBreak(),
        "Percent of capacity used: " + str(round(state.percent_used, 1)) + "%",
        LineBreak(),
        "Full-flow velocity: " + str(round(state.velocity, 2)) + " ft/s",
        LineBreak(),
        "(Pipes are considered adequate here when the flow uses "
        + str(int(ALLOWED_PERCENT_FULL)) + "% of capacity or less.)",
    ]

    if state.verdict == "UNDERSIZED":
        content.append(HorizontalRule())
        if state.recommended > 0:
            content.append("Recommended minimum diameter: "
                           + str(state.recommended) + " inches")
        else:
            content.append("No standard size up to 72 inches is large enough "
                           "at this slope. Consider a steeper slope, multiple "
                           "pipes, or a box culvert (ask an engineer).")

    if len(state.warnings) > 0:
        content.append(HorizontalRule())
        content.append("Warnings:")
        for note in state.warnings:
            content.append(LineBreak())
            content.append(note)

    content += [
        HorizontalRule(),
        Button("Change Pipe", pipe_page),
        Button("Change Drainage Area", watershed_page),
        Button("View History", history_page),
        Button("Start Over", restart),
    ]
    return Page(state, content)


@route
def history_page(state: State) -> Page:
    # Page 5: lists every pipe check. The loop goes through state.history
    # (a list of PipeCheck) and uses the verdict and percent_used of each one
    # to count the adequate pipes and find the highest percent used.
    content = [Header("Past Checks")]

    if len(state.history) == 0:
        content.append("No checks yet. Check a pipe to see it listed here.")

    adequate_count = 0
    highest_percent = 0.0
    number = 1
    for check in state.history:
        content.append(LineBreak())
        content.append(str(number) + ". " + str(check.diameter) + " in "
                       + check.material + " | flow "
                       + str(round(check.design_flow, 2)) + " cfs | "
                       + str(round(check.percent_used, 1)) + "% used | "
                       + check.verdict)
        if check.verdict == "ADEQUATE":
            adequate_count += 1
        if check.percent_used > highest_percent:
            highest_percent = check.percent_used
        number += 1

    if len(state.history) > 0:
        content += [
            HorizontalRule(),
            "Summary:",
            LineBreak(),
            str(adequate_count) + " of " + str(len(state.history))
            + " checks were adequate.",
            LineBreak(),
            "Highest percent of capacity used: " + str(round(highest_percent, 1)) + "%",
        ]

    content.append(HorizontalRule())
    # only show this if a check has been done, since results need one
    if state.verdict != "":
        content.append(Button("Back to Results", results_page))
    content.append(Button("Home", index))
    if len(state.history) > 0:
        content.append(Button("Clear History", clear_history))
    return Page(state, content)


@route
def clear_history(state: State) -> Page:
    # Empties the history list
    state.history = []
    return history_page(state)


@route
def restart(state: State) -> Page:
    # Resets everything except the history
    fresh = new_state()
    fresh.history = state.history
    return index(fresh)


set_website_title("Culvert Size Checker")
set_site_information(
    author="Jacob Burgos",
    description="Checks whether a drainage pipe or culvert is big enough.",
    sources="Rational Method and Manning's equation. Built with Drafter and LLM help.",
    planning=["fnlprojectcisc0.pdf", "Designphase.docx"],
    links=["https://github.com/jsburgos07/Culvert-Checker"]
)
hide_debug_information()
set_website_framed(False)
start_server(new_state())

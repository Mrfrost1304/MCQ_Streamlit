from __future__ import annotations

from pathlib import Path
import re
import random

import pandas as pd
import streamlit as st


APP_DIR = Path(__file__).parent
DEFAULT_WORKBOOK = APP_DIR / "MCQ_Master_250.xlsx"


def normalise(value: object) -> str:
    """Return a clean string, treating empty spreadsheet cells as blank."""
    return "" if pd.isna(value) else str(value).strip()


def answer_choice_columns(columns: list[str]) -> list[str]:
    """Find answer-choice columns, including names such as '(optional)'."""
    found: list[tuple[int, str]] = []
    for column in columns:
        match = re.match(r"^Answer Choice\s*(\d+)", column, re.IGNORECASE)
        if match:
            found.append((int(match.group(1)), column))
    return [column for _, column in sorted(found)]


@st.cache_data(show_spinner="Loading question bank...")
def load_questions(workbook_path: str) -> pd.DataFrame:
    """Read every sheet in a workbook into one standard question bank."""
    sheets = pd.read_excel(workbook_path, sheet_name=None, engine="openpyxl")
    rows: list[dict[str, object]] = []

    required = {"Question Text", "Answer Choice 1", "Answer Choice 2", "Correct Answer"}
    for sheet_name, frame in sheets.items():
        frame.columns = [normalise(column) for column in frame.columns]
        missing = required - set(frame.columns)
        if missing:
            raise ValueError(f"Sheet '{sheet_name}' is missing: {', '.join(sorted(missing))}")

        for _, row in frame.iterrows():
            question = normalise(row["Question Text"])
            if not question:
                continue

            choice_columns = answer_choice_columns(list(frame.columns))
            choices = [normalise(row[column]) for column in choice_columns]
            choices = [choice for choice in choices if choice]
            answer_text = normalise(row["Correct Answer"])
            match = re.search(r"(?:choice|option)?\s*(\d+)", answer_text, re.IGNORECASE)
            if not match or not 1 <= int(match.group(1)) <= len(choices):
                raise ValueError(
                    f"Invalid correct answer '{answer_text}' in sheet '{sheet_name}' for: {question[:70]}"
                )

            rows.append(
                {
                    "id": len(rows),
                    "sheet": sheet_name,
                    "topic": normalise(row.get("Topic", "Uncategorised")) or "Uncategorised",
                    "difficulty": normalise(row.get("Difficulty Level", "Unspecified")) or "Unspecified",
                    "question": question,
                    "choices": choices,
                    "correct_index": int(match.group(1)) - 1,
                }
            )

    if not rows:
        raise ValueError("No questions were found in the workbook.")
    return pd.DataFrame(rows)


def reset_session() -> None:
    st.session_state.current = 0
    st.session_state.answers = {}
    st.session_state.submitted = set()
    st.session_state.question_order = []
    st.session_state.choice_orders = {}
    for key in list(st.session_state):
        if key.startswith("answer_"):
            del st.session_state[key]


st.set_page_config(page_title="MCQ Practice", page_icon="📝", layout="centered")
st.title("📝 MCQ Practice")
st.caption("Practice questions from every worksheet in your Excel question bank.")

with st.sidebar:
    st.header("Question bank")
    uploaded_file = st.file_uploader("Use another Excel workbook", type=["xlsx"])
    source = uploaded_file if uploaded_file is not None else DEFAULT_WORKBOOK

try:
    questions = load_questions(source)
except Exception as error:
    st.error(f"Could not load the question bank: {error}")
    st.stop()

with st.sidebar:
    st.success(f"{len(questions)} questions loaded")
    selected_topics = st.multiselect("Topics", sorted(questions["topic"].unique()), default=sorted(questions["topic"].unique()))
    selected_difficulties = st.multiselect(
        "Difficulty", sorted(questions["difficulty"].unique()), default=sorted(questions["difficulty"].unique())
    )

filtered = questions[
    questions["topic"].isin(selected_topics) & questions["difficulty"].isin(selected_difficulties)
].reset_index(drop=True)

filter_key = tuple(filtered["id"].tolist())
if st.session_state.get("filter_key") != filter_key:
    st.session_state.filter_key = filter_key
    reset_session()
if "current" not in st.session_state:
    reset_session()

if filtered.empty:
    st.info("No questions match these filters. Choose at least one topic and difficulty.")
    st.stop()

if not st.session_state.question_order:
    st.session_state.question_order = random.sample(filtered["id"].tolist(), len(filtered))
    for question_id in st.session_state.question_order:
        choice_count = len(questions.loc[questions["id"] == question_id, "choices"].iloc[0])
        st.session_state.choice_orders[question_id] = random.sample(range(choice_count), choice_count)

# The shuffled question IDs are used for navigation; filtering itself remains stable.
ordered = filtered.set_index("id").loc[st.session_state.question_order].reset_index()

current = min(st.session_state.current, len(ordered) - 1)
st.session_state.current = current
item = ordered.iloc[current]
question_id = int(item["id"])
answer_key = f"answer_{question_id}"

answered_count = len(set(filtered["id"]) & set(st.session_state.submitted))
correct_count = sum(
    st.session_state.answers.get(int(row.id)) == row.correct_index
    for row in filtered.itertuples()
    if int(row.id) in st.session_state.submitted
)
st.progress(answered_count / len(ordered), text=f"Answered {answered_count} of {len(ordered)}")
st.write(f"### Question {current + 1} of {len(ordered)}")
st.caption(f"{item['topic']} · {item['difficulty']} · Sheet: {item['sheet']}")
st.write(item["question"])

choice_order = st.session_state.choice_orders[question_id]
labels = [f"{chr(65 + display_index)}. {item['choices'][original_index]}" for display_index, original_index in enumerate(choice_order)]
saved_answer = st.session_state.answers.get(question_id)
default_index = choice_order.index(saved_answer) if saved_answer is not None else None
choice = st.radio(
    "Choose one answer",
    labels,
    index=default_index,
    key=answer_key,
    label_visibility="collapsed",
    disabled=question_id in st.session_state.submitted,
)
selected_index = choice_order[labels.index(choice)] if choice is not None else None
if selected_index is not None:
    st.session_state.answers[question_id] = selected_index

if question_id in st.session_state.submitted:
    if selected_index == item["correct_index"]:
        st.success("Correct! 🎉")
    else:
        correct_display_index = choice_order.index(item["correct_index"])
        st.error(f"Not quite. The correct answer is {labels[correct_display_index]}")
    st.caption(
        f"Verified against Excel: Correct Answer = Choice {item['correct_index'] + 1} "
        f"({item['choices'][item['correct_index']]})"
    )
else:
    if st.button("Check answer", type="primary", use_container_width=True):
        if selected_index is None:
            st.warning("Choose an answer before checking it.")
        else:
            st.session_state.submitted.add(question_id)
            st.rerun()

previous, score, next_question = st.columns([1, 2, 1])
with previous:
    if st.button("← Previous", use_container_width=True, disabled=current == 0):
        st.session_state.current -= 1
        st.rerun()
with score:
    st.metric("Score", f"{correct_count} / {answered_count}")
with next_question:
    if st.button("Next →", use_container_width=True, disabled=current == len(ordered) - 1):
        st.session_state.current += 1
        st.rerun()

st.divider()
left, right = st.columns(2)
with left:
    if st.button("Restart this practice set", use_container_width=True):
        reset_session()
        st.rerun()
with right:
    if answered_count == len(ordered):
        st.success(f"Finished! Final score: {correct_count}/{len(ordered)}")

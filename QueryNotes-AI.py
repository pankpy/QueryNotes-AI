# pip install crewai langchain-google-genai google-generativeai python-docx pandas openpyxl


import streamlit as st
import pandas as pd
from docx import Document
from docx.shared import RGBColor, Pt
from crewai import Agent, Task, Crew, LLM
import os
from datetime import datetime
import google.generativeai as genai
from crewai import Process
from dotenv import load_dotenv

load_dotenv()
api_key = os.getenv("GOOGLE_API_KEY")

MODEL_NAME = "gemini-2.5-flash"
MAX_QUESTIONS = 50

FORMAT_INSTRUCTIONS = """Use this format:
- Start sections with ## SECTION_NAME (e.g., ## Definition, ## Key Points, ## Example)
- Use simple language, examples, numbered steps
- Include relevant sections like: Definition, Explanation, Key Points, Steps, Example, Summary
- No other markdown formatting

Example format:
## Definition
[explanation here]

## Key Points
1. Point one
2. Point two

## Example
[example here]"""


def get_answer_with_crewai(user_query, gemini_llm):
    try:
        researcher = Agent(
            role="Research Specialist",
            goal="Analyze questions and identify key concepts",
            backstory="Expert tutor who identifies learning needs.",
            verbose=False,
            allow_delegation=False,
            llm=gemini_llm
        )

        writer = Agent(
            role="Content Writer",
            goal="Create clear, student-friendly explanations with proper formatting",
            backstory="Skilled educator who explains concepts simply with clear section headers.",
            verbose=False,
            allow_delegation=False,
            llm=gemini_llm
        )

        quality_checker = Agent(
            role="Quality Checker",
            goal="Ensure accuracy and completeness",
            backstory="Experienced teacher ensuring study material quality.",
            verbose=False,
            allow_delegation=False,
            llm=gemini_llm
        )

        research_task = Task(
            description=f"Analyze: {user_query}\n\nIdentify key concepts.",
            expected_output="Analysis of concepts",
            agent=researcher
        )

        writing_task = Task(
            description=f"Create student-friendly answer for: {user_query}\n\n{FORMAT_INSTRUCTIONS}",
            expected_output="Clear, comprehensive answer with sections",
            agent=writer,
            context=[research_task]
        )

        quality_task = Task(
            description="Review answer for clarity, accuracy, format. Ensure student-ready.",
            expected_output="Polished final answer",
            agent=quality_checker,
            context=[writing_task]
        )

        crew = Crew(
            agents=[researcher, writer, quality_checker],
            tasks=[research_task, writing_task, quality_task],
            process=Process.sequential,
            verbose=False
        )

        result = crew.kickoff()
        return result.raw if hasattr(result, 'raw') else str(result)
    except Exception as e:
        return f"Error: {str(e)}"


def get_answer_original(user_query, api_key):
    try:
        prompt = (
            f"You are an expert tutor. Question: {user_query}\n\n"
            f"Provide clear, comprehensive answer with proper formatting.\n\n{FORMAT_INSTRUCTIONS}"
        )

        model = genai.GenerativeModel(
            model_name=MODEL_NAME,
            generation_config={"temperature": 0.1}
        )
        response = model.generate_content(prompt)
        return response.text
    except Exception as e:
        return f"Error: {str(e)}"


def format_answer_in_doc(doc, answer_text):
    """Parse answer text and format sections with colored headers, removing markdown"""
    lines = answer_text.split('\n')

    for line in lines:
        line = line.strip()

        if not line:
            continue

        if line.startswith('#'):
            # Section header (## Header or ### Header)
            header_text = line.lstrip('#').strip().replace('**', '')
            run = doc.add_paragraph().add_run(header_text)
            run.bold = True
            run.font.size = Pt(12)
            run.font.color.rgb = RGBColor(76, 132, 234)
        else:
            # Regular text - remove bold markers
            doc.add_paragraph(line.replace('**', ''))


def generate_docx(questions, use_crewai, api_key, gemini_llm):
    """Generate docx with error handling that saves progress"""
    doc = Document()
    doc.add_heading('Study Notes - QueryNotes-AI', 0)
    doc.add_paragraph(f'Generated: {datetime.now().strftime("%B %d, %Y at %I:%M %p")}')
    doc.add_paragraph()

    successfully_processed = 0
    failed_questions = []
    
    # Create a single placeholder for progress updates (CHANGE 1)
    progress_placeholder = st.empty()

    for i, question in enumerate(questions):
        try:
            # Add question
            q_run = doc.add_paragraph().add_run(f"Q{i + 1}: {question}")
            q_run.bold = True
            q_run.font.color.rgb = RGBColor(255, 0, 0)

            # Generate answer
            try:
                answer = get_answer_with_crewai(question, gemini_llm) if use_crewai else get_answer_original(
                    question, api_key)
                
                # Update progress in same location (CHANGE 1)
                progress_placeholder.success(f"✅ Q{i + 1}/{len(questions)} completed {'(Multi-Agent)' if use_crewai else ''}")

                # Add formatted answer
                doc.add_paragraph("Answer:")
                format_answer_in_doc(doc, answer)

                successfully_processed += 1

            except Exception as e:
                error_msg = f"Error generating answer: {str(e)}"
                doc.add_paragraph(f"Answer: {error_msg}")
                progress_placeholder.error(f"❌ Q{i + 1} failed: {str(e)}")
                failed_questions.append((i + 1, question, str(e)))

            # Add separator
            doc.add_paragraph()
            doc.add_paragraph("─" * 50)
            doc.add_paragraph()

        except Exception as outer_error:
            # If even adding the question fails, log it and continue
            progress_placeholder.error(f"❌ Critical error at Q{i + 1}: {str(outer_error)}")
            failed_questions.append((i + 1, question, f"Critical error: {str(outer_error)}"))
            continue

    # Add summary at the end
    doc.add_paragraph()
    doc.add_heading('Generation Summary', level=1)
    summary_para = doc.add_paragraph()
    summary_run = summary_para.add_run(
        f"Successfully processed: {successfully_processed}/{len(questions)} questions"
    )
    summary_run.font.color.rgb = RGBColor(76, 175, 80) if successfully_processed == len(questions) else RGBColor(255, 152, 0)

    if failed_questions:
        doc.add_paragraph()
        doc.add_heading('Failed Questions', level=2)
        for q_num, q_text, error in failed_questions:
            fail_para = doc.add_paragraph()
            fail_run = fail_para.add_run(f"Q{q_num}: {q_text[:50]}... - {error}")
            fail_run.font.color.rgb = RGBColor(244, 67, 54)

    # Save in current working directory
    filename = f"Study_Notes_{datetime.now().strftime('%Y%m%d_%H%M%S')}.docx"
    doc.save(filename)

    # Only show the local path when running outside the hosted app
    if not os.path.exists("/app/python/source_code/"):
        progress_placeholder.info(f"📁 File saved: {os.path.abspath(filename)}")

    return filename, successfully_processed, len(failed_questions)


# STREAMLIT UI CODE

# THEME SWITCH
# PAGE CONFIG ---
st.set_page_config(
    page_title="QueryNotes-AI",
    layout="wide",
    initial_sidebar_state="collapsed",
    page_icon="📚"
)


# --- THEME FUNCTION ---
def apply_theme(theme: str):
    """Injects CSS styles for the selected theme (red, green, blue)."""

    if theme == "red":
        header_bg = "linear-gradient(135deg, #ff9a9e 0%, #ff4b4b 100%)"
        button_bg = "linear-gradient(135deg, #ff7b7b 0%, #ff4b4b 100%)"
        button_hover = "linear-gradient(135deg, #ff5252 0%, #ff0000 100%)"
        info_bg = "#fff5f5"
        border_color = "#ff4b4b"
        shadow_color = "rgba(255, 75, 75, 0.3)"

    elif theme == "green":
        header_bg = "linear-gradient(135deg, #a7f3d0 0%, #10b981 100%)"
        button_bg = "linear-gradient(135deg, #34d399 0%, #10b981 100%)"
        button_hover = "linear-gradient(135deg, #22c55e 0%, #059669 100%)"
        info_bg = "#f0fdf4"
        border_color = "#10b981"
        shadow_color = "rgba(16, 185, 129, 0.3)"

    else:  # blue (your original theme)
        header_bg = "linear-gradient(135deg, #667eea 0%, #764ba2 100%)"
        button_bg = "linear-gradient(135deg, #667eea 0%, #764ba2 100%)"
        button_hover = "linear-gradient(135deg, #5a67d8 0%, #6b46c1 100%)"
        info_bg = "#f0f2f6"
        border_color = "#667eea"
        shadow_color = "rgba(102, 126, 234, 0.3)"

    # --- Apply theme ---
    st.markdown(f"""
    <style>
        .main > div {{padding-top: 1rem;}}
        .block-container {{padding-top: 4.5rem; padding-bottom: 1rem;}}

        /* Top nav bar: themed background, theme radio on the left, title centered */
        header[data-testid="stHeader"] {{
            background: {header_bg};
            height: 3.5rem;
            box-shadow: 0 2px 8px {shadow_color};
        }}
        header[data-testid="stHeader"] * {{color: white !important;}}
        .st-key-theme_choice {{
            position: fixed; top: 0.6rem; left: 1rem;
            width: auto; z-index: 1000003;
        }}
        .st-key-theme_choice p, .st-key-theme_choice label {{color: white !important;}}
        .nav-title {{
            position: fixed; top: 0; left: 0; right: 0; height: 3.5rem;
            display: flex; align-items: center; justify-content: center;
            color: white; font-size: 1.25rem; font-weight: 700;
            z-index: 1000001; pointer-events: none;
        }}
        h1 {{font-size: 1.8rem !important; margin-bottom: 0.3rem !important;}}
        h2 {{font-size: 1.3rem !important; margin-top: 0.5rem !important;}}
        h3 {{font-size: 1.1rem !important; margin: 0.3rem 0 !important;}}
        .stTextArea textarea {{font-size: 14px !important; min-height: 200px !important;}}

        div[data-testid="stButton"] button {{
            background: {button_bg};
            color: white; font-weight: bold; border-radius: 8px;
            padding: 0.6rem 1.5rem; border: none;
            transition: all 0.2s ease-in-out;
        }}
        div[data-testid="stButton"] button:hover {{
            background: {button_hover};
            transform: scale(1.03);
        }}

        .compact-header {{
            background: {header_bg};
            color: white; padding: 1.2rem; border-radius: 10px;
            text-align: center; margin-bottom: 1rem;
            box-shadow: 0 4px 12px {shadow_color};
        }}

        .info-card {{
            background: {info_bg};
            padding: 0.8rem;
            border-radius: 8px;
            border-left: 4px solid {border_color};
            margin: 0.5rem 0;
        }}

        .stat-badge {{
            background: {button_bg};
            color: white;
            padding: 0.5rem 1rem;
            border-radius: 8px;
            text-align: center;
            font-weight: bold;
        }}
    </style>
    """, unsafe_allow_html=True)


# --- THEME SELECTOR (UI) ---
# Rendered in the top nav bar via CSS (see apply_theme)
theme_choice = st.radio(
    "🎨 Choose Theme:",
    ["blue", "green", "red"],
    index=0,
    horizontal=True,
    key="theme_choice",
    label_visibility="collapsed"
)

# --- APPLY SELECTED THEME ---
apply_theme(theme_choice)

# --- HEADER (shown in the top nav bar) ---
st.markdown("""
<div class="nav-title">📚 QueryNotes-AI - Learning Assistant</div>
""", unsafe_allow_html=True)
st.caption("Create Study Notes with AI | Powered by Google Gemini & Multi-Agent AI")

left_col, right_col = st.columns([2, 1], gap="medium")

with left_col:
    if not api_key:
        st.warning("Please save gemini API key in .env to continue.")
        st.stop()

    GEMINI_LLM = None
    try:
        GEMINI_LLM = LLM(model=f"gemini/{MODEL_NAME}", temperature=0.1, api_key=api_key)
    except Exception as e:
        st.warning(f"⚠️ Multi-Agent AI unavailable: {e}")

    try:
        genai.configure(api_key=api_key)
        os.environ["GOOGLE_API_KEY"] = api_key
    except Exception as e:
        st.error(f"❌ Error: {e}")
        st.stop()

    st.markdown("### ✍️ Enter Your Study Questions")

    tab1, tab2 = st.tabs(["📝 Type Questions", "📤 Upload Excel"])

    with tab1:
        text_questions = st.text_area(
            "One question per line",
            height=150,
            placeholder="What is photosynthesis?\nExplain Newton's laws of motion\nDescribe the water cycle\nWhat is the structure of an atom?\n\n\nOne question per row",
            label_visibility="collapsed"
        )

    with tab2:
        st.markdown("""
            <div class="info-card">
            <strong>📌 Excel Format:</strong><br>
            • Put all questions in <strong>Column A</strong><br>
            • Start from <strong>Row 2</strong> (Row 1 can be header)<br>
            • One question per row<br>
            </div>
            """, unsafe_allow_html=True)

        uploaded_file = st.file_uploader(
            "Upload .xlsx file (Questions in Column A, starting Row 2)",
            type=["xlsx"],
            label_visibility="collapsed"
        )
        if uploaded_file:
            st.info("✅ File uploaded successfully")

    use_crewai = st.checkbox("🤖 Multi-Agent AI", value=False, help="Use 3 AI agents for better answers. For fast processing, uncheck this box.")
    # Parse Questions
    questions = []
    if text_questions:
        questions += [q.strip() for q in text_questions.strip().split('\n') if q.strip()]

    if uploaded_file:
        try:
            df = pd.read_excel(uploaded_file)
            if len(df.columns) > 0:
                excel_questions = df[df.columns[0]].dropna().astype(str).tolist()
                questions += excel_questions
                st.success(f"✅ Loaded {len(excel_questions)} questions from Excel")
        except Exception as e:
            st.error(f"❌ Excel error: {e}")

    if len(questions) > MAX_QUESTIONS:
        st.warning(f"⚠️ Only the first {MAX_QUESTIONS} questions will be processed ({len(questions)} provided).")
        questions = questions[:MAX_QUESTIONS]

    if st.button("🚀 Generate My Study Notes Now!", use_container_width=True):
        if not questions:
            st.warning("⚠️ Please enter or upload questions")
        else:
            progress_placeholder = st.empty()

            try:
                with st.spinner("🤖 Generating study notes..."):
                    output_file, success_count, fail_count = generate_docx(questions, use_crewai, api_key, GEMINI_LLM)

                if fail_count == 0:
                    st.balloons()
                else:
                    st.warning(f"⚠️ Completed with {success_count} successful, {fail_count} failed")

                with open(output_file, "rb") as f:
                    st.download_button(
                        "📥 Download Study Notes (Word Document)",
                        data=f,
                        file_name=output_file,
                        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        use_container_width=True
                    )

                if fail_count > 0:
                    st.info("💡 Check the end of the document for failed questions summary")
                else:
                    st.info("💡 Tip: Print and highlight key points for better retention!")

            except Exception as e:
                st.error(f"❌ Critical Error: {str(e)}")

with right_col:
    st.markdown("""
    <div class="info-card">
    <strong>✨ Features:</strong><br>
    • AI-generated study notes<br>
    • Multi-agent analysis<br>
    • Word document export
    </div>
    """, unsafe_allow_html=True)

    st.markdown("""
    <div class="info-card">
    <strong>📚 Perfect For:</strong><br>
    • Exam/Interview/Assignment Preparation<br>
    • Concept clarification<br>
    • Note making<br>
    </div>
    """, unsafe_allow_html=True)

    st.markdown("""
    <div class="info-card">
    <strong>🎓 All Subjects:</strong><br>
    Science • Math • History<br>
    Literature • Computer Science<br>
    Languages • And more!<br>
    </div>
    """, unsafe_allow_html=True)

    if st.button("🔍 Test Connection", use_container_width=True):
        try:
            genai.GenerativeModel(model_name=MODEL_NAME).generate_content("Say 'OK'")
            st.success("✅ Connection OK!")
        except Exception as e:
            st.error(f"❌ Failed: {e}")

st.markdown(
    "<p style='text-align: center; color: #666; font-size: 0.8rem;'>Made with ❤️ for students | Study Smart, Not Hard</p>",
    unsafe_allow_html=True)

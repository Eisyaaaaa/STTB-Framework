"""Resident-facing pages for the STTB survey."""
import base64
import os
from html import escape
from pathlib import Path

import folium
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

import survey

ASSETS = Path(__file__).parent
INSTRUMENT = "STTB-FYP1-75"
RAPID_INSTRUMENT = "STTB-RAPID-15"
# The hosted demo has no lasting storage, so nothing a visitor submits is kept.
DEMO = os.environ.get("STTB_DEMO") == "1"
PILLARS_MS = ["Ketelusan & Kebolehcapaian", "Etika & Tanggungjawab", "Privasi & Kawalan",
              "Keselamatan & Kebolehpercayaan", "Inklusi Digital & Kesaksamaan"]
SCORE_COLUMNS = ["ps1_transparency", "ps2_ethics", "ps3_privacy", "ps4_security", "ps5_inclusion"]
PILLAR_STEPS = {
    pillar: [step for step, question in enumerate(survey.QUESTIONS) if question["pillar"] == pillar]
    for pillar in survey.SURVEY_METADATA["pillars"]
}


def tr(en, ms):
    return ms if st.session_state.language == "Bahasa Melayu" else en


def go(page):
    st.session_state.page = page


def link(label, page, key, primary=False):
    return st.button(label, key=key, on_click=go, args=(page,),
                     type="primary" if primary else "tertiary", width="stretch" if primary else "content")


def title(value, level=1):
    st.html(f'<h{level} class="resident-title">{escape(value)}</h{level}>')


def names():
    return tr([p["name"] for p in survey.SURVEY_METADATA["pillars"].values()], PILLARS_MS)


def navigation():
    with st.container(key="resident_nav", horizontal=True, vertical_alignment="center"):
        logo = base64.b64encode((ASSETS / "sttb_hornbill_logo.png").read_bytes()).decode()
        st.html(
            f'<div class="wordmark"><img alt="Sarawak Tech-Trust Barometer" '
            f'width="960" height="327" src="data:image/png;base64,{logo}"></div>'
        )
        for label, lang in [("EN", "English"), ("Bahasa Melayu", "Bahasa Melayu")]:
            st.button(label, type="primary" if st.session_state.language == lang else "tertiary",
                      key="language_" + lang, on_click=st.session_state.__setitem__, args=("language", lang))


    state = st.session_state
    current_page = "Dashboard" if state.page == "Welcome & Overview" else state.page
    pages = [
        ("home", "Home", tr("Home", "Utama")),
        ("survey", "Public Survey Form", tr("Survey", "Tinjauan")),
        ("results", "Dashboard", tr("Results", "Keputusan")),
        ("about", "About", tr("About the study", "Tentang kajian")),
        ("help", "Help / Feedback", tr("Help", "Bantuan")),
    ]
    if state.admin_mode:
        pages.append(("admin", "Admin Panel", "Admin"))
    with st.container(key="resident_pages", horizontal=True, vertical_alignment="center"):
        for key, page, label in pages:
            active = page == current_page
            st.button(label, key=f"nav_{key}", type="primary" if active else "tertiary",
                      help=tr("Current page", "Halaman semasa") if active else None,
                      on_click=go, args=(page,))
        night = state.theme_mode == "Dark Mode"
        st.button(tr("Light mode", "Mod cerah") if night else tr("Dark mode", "Mod gelap"), key="theme_toggle_btn",
                  type="tertiary", on_click=state.__setitem__,
                  args=("theme_mode", "Light Mode" if night else "Dark Mode"))


def demo_notice():
    if DEMO:
        st.info(tr("Demo version: you can try the survey, but answers and feedback are not saved.",
                   "Versi demo: anda boleh mencuba tinjauan, tetapi jawapan dan maklum balas tidak disimpan."))


def data_use():
    if DEMO:
        st.write(tr("This is a demo. Your answers are used to show your score and are not saved.",
                    "Ini ialah demo. Jawapan anda digunakan untuk memaparkan skor dan tidak disimpan."))
        return
    st.write(tr("The study stores your survey choices with your age group, gender, occupation and division. "
                "These help researchers compare experiences across groups. The survey asks for no name or contact details.",
                "Kajian menyimpan jawapan anda bersama kumpulan umur, jantina, pekerjaan dan bahagian anda. "
                "Maklumat ini membantu penyelidik membandingkan pengalaman antara kumpulan. Nama dan maklumat hubungan tidak diminta."))
    st.write(tr("Your answers are saved to the study database when you submit. Until then, they stay in this session.",
                "Jawapan disimpan dalam pangkalan data kajian apabila anda menghantar borang. Sebelum itu, jawapan hanya disimpan dalam sesi ini."))


def home():
    with st.container(key="resident_home"):
        intro, details = st.columns([1.52, 1], gap="large", vertical_alignment="center")
        with intro:
            st.html('<p class="project-name">Sarawak Tech-Trust Barometer</p>')
            title(tr("How much do you trust digital services in Sarawak?",
                     "Sejauh manakah anda mempercayai perkhidmatan digital di Sarawak?"))
            st.html('<p class="resident-intro">' + tr(
                "The Sarawak Tech-Trust Barometer is a final-year project at the University of Technology Sarawak. "
                "It measures how much residents trust the digital services they use every day, such as paying a bill or applying for a permit online. "
                "Your answers show what gives people confidence and what makes them hesitate, so that digital services in Sarawak can be made more trustworthy.",
                "Sarawak Tech-Trust Barometer ialah sebuah projek tahun akhir di University of Technology Sarawak. "
                "Ia mengukur tahap kepercayaan penduduk terhadap perkhidmatan digital yang digunakan setiap hari, seperti membayar bil atau memohon permit dalam talian. "
                "Jawapan anda menunjukkan perkara yang membuatkan orang yakin atau ragu-ragu, supaya perkhidmatan digital di Sarawak dapat dipercayai dengan lebih baik."
            ) + '</p>')
            in_progress = bool(st.session_state.get("resident_answers"))
            if st.session_state.get("resident_result"):
                action = tr("View your survey score", "Lihat skor tinjauan anda")
            elif in_progress:
                action = tr("Continue your survey", "Teruskan tinjauan")
            else:
                action = tr("Take the survey", "Mulakan tinjauan")
            link(action + "  →", "Public Survey Form", "start_survey", True)
            link(tr("Explore survey results  →", "Terokai keputusan tinjauan  →"), "Dashboard", "explore_results")
        with details, st.container(key="before_you_start"):
            st.subheader(tr("Before you start", "Sebelum anda bermula"))
            st.write(tr("Open to Sarawak residents aged 18 and above.",
                        "Terbuka kepada penduduk Sarawak yang berumur 18 tahun ke atas."))
            st.write(tr("75 questions across five topics", "75 soalan merangkumi lima topik"))
            with st.expander(tr("Read how your answers will be used", "Ketahui cara jawapan anda akan digunakan")):
                data_use()
        framework_overview()


def framework_overview():
    prompts = tr([
        "Before you start an online application, can you find the fees, the steps and the documents you need?",
        "If your application is rejected by mistake, who can explain the decision and put it right?",
        "When an app asks for your location, do you know why it needs it and can you choose whether to share it?",
        "If your connection drops while you pay a bill, can you safely check whether the payment went through?",
        "Could someone with a weak internet connection, low vision or little experience online use the same service?",
    ], [
        "Sebelum mengisi permohonan dalam talian, mudahkah anda mencari maklumat tentang bayaran, langkah permohonan dan dokumen yang diperlukan?",
        "Jika permohonan anda tersilap ditolak, siapa yang boleh menjelaskan keputusan itu dan membetulkannya?",
        "Apabila aplikasi meminta lokasi anda, adakah anda tahu sebabnya dan boleh memilih sama ada mahu berkongsinya?",
        "Jika sambungan internet terputus semasa anda membayar bil, bolehkah anda menyemak dengan selamat sama ada bayaran itu berjaya?",
        "Bolehkah seseorang yang mengalami masalah penglihatan, kurang biasa menggunakan internet atau mempunyai sambungan yang lemah menggunakan perkhidmatan yang sama?",
    ])
    rows = "".join(
        f"<div><dt>{escape(name)}</dt><dd>{escape(prompt)}</dd></div>"
        for name, prompt in zip(names(), prompts)
    )
    with st.container(key="framework_overview"):
        st.subheader(tr("Five ways to think about digital trust", "Lima sudut untuk memahami kepercayaan digital"))
        st.write(tr("The STTB framework groups 15 aspects of trust into five pillars. Think of a digital service you used recently. "
                    "What would your experience tell you about each pillar?",
                    "Kerangka STTB mengelompokkan 15 aspek kepercayaan kepada lima tonggak. Cuba ingat satu perkhidmatan digital "
                    "yang baru anda gunakan. Apakah yang anda perhatikan tentang setiap tonggak ini?"))
        st.html(f'<dl class="pillar-guide">{rows}</dl>')
    with st.container(key="reading_results"):
        st.subheader(tr("What can I learn from the results?", "Apakah yang boleh saya pelajari daripada keputusan ini?"))
        st.write(tr("You might feel confident making an online payment and still wonder who can see your transaction history. "
                    "After the survey, your five scores show where you feel most confident and where you have concerns.",
                    "Anda mungkin yakin membuat bayaran dalam talian, tetapi masih tertanya-tanya siapa yang boleh melihat sejarah transaksi anda. "
                    "Selepas tinjauan, lima skor anda menunjukkan aspek yang paling anda yakini dan perkara yang masih membimbangkan anda."))
        st.write(tr("To explore other residents’ experiences, choose a division on the results page. "
                    "Compare its pillar scores on the 0–100 scale and check how many people responded. "
                    "Those averages describe the people who took part. A division with no responses has yet to be heard from.",
                    "Untuk mengetahui pengalaman penduduk lain, pilih satu bahagian pada halaman keputusan. "
                    "Bandingkan skor tonggaknya pada skala 0–100 dan lihat berapa ramai yang menjawab. "
                    "Purata itu menggambarkan pengalaman peserta tinjauan. Jika belum ada respons, pengalaman penduduk di bahagian itu belum direkodkan."))


# STTB study guide. Labels and scope follow thesis Tables 2.1 and 2.2 and Appendix A.
# The guide is display text only. The original survey and its item IDs stay unchanged.
STUDY_EN = {
    "P1": (
        "This pillar looks at how openly providers share important information and how easily you can find, understand and check it.",
        [
            ("Information Asymmetry", "A provider knows more about a service than you can find out or verify before making a decision."),
            ("Digital Exclusion", "Language barriers, unclear instructions or technical terms make it difficult to get or understand information about a service."),
            ("Concealment of Truth", "A provider leaves out important facts, such as service limitations, known problems or changes that affect you."),
        ],
    ),
    "P2": (
        "This pillar looks at whether digital services treat people fairly and whether providers take responsibility for their decisions.",
        [
            ("Algorithmic Bias", "An automated system makes unfair decisions, for example by treating people in similar situations differently because of their background."),
            ("Lack of Accountability", "A provider fails to take responsibility for a problem, investigate a complaint or correct a mistake."),
            ("Breach of Trust", "A provider breaks a promise, ignores its own policies or fails to look after users’ interests."),
        ],
    ),
    "P3": (
        "This pillar looks at the choices you have over your personal information and how well you feel a service protects your identity and records.",
        [
            ("Digital Resignation", "You feel you have little choice but to accept how a service collects or uses your personal information."),
            ("Unauthorised Intrusion", "Someone accesses or shares your personal information without permission, or a service collects more information than it needs."),
            ("Identity Theft & Data Falsification", "Someone uses your identity to impersonate you or changes your personal records without permission."),
        ],
    ),
    "P4": (
        "This pillar looks at whether you can rely on a service to work safely and accurately, stay available and recover after a disruption.",
        [
            ("Systemic Fragility", "A technical problem can easily disrupt the service and make it difficult to restore essential functions."),
            ("Frequent Outages", "Repeated interruptions prevent you from using a service or finishing an online task when you need to."),
            ("Software Integrity Gaps", "Unresolved software errors or security weaknesses can cause a service to process information incorrectly or operate unsafely."),
        ],
    ),
    "P5": (
        "This pillar looks at whether people across Sarawak have a fair opportunity to use digital services, wherever they live and whatever their abilities or experience.",
        [
            ("Geographic Coverage", "How easily people in urban, rural and remote communities can get a reliable internet connection and access online services."),
            ("Digital Literacy Support", "The guidance, training and practical help people can get to use digital services safely and confidently."),
            ("Inclusivity for Marginalised Groups", "How well services meet the needs of older adults, people with disabilities and people with limited digital skills or internet access."),
        ],
    ),
}

STUDY_MS = {
    "P1": (
        "Tonggak ini menilai sejauh mana penyedia perkhidmatan berkongsi maklumat penting secara terbuka dan betapa mudahnya anda mencari, memahami dan menyemak maklumat itu.",
        [
            ("Ketidakseimbangan Maklumat", "Penyedia perkhidmatan mengetahui perkara penting yang sukar anda ketahui atau sahkan sebelum membuat keputusan."),
            ("Peminggiran Digital", "Halangan bahasa, arahan yang kurang jelas atau istilah teknikal menyukarkan anda mendapatkan atau memahami maklumat tentang perkhidmatan."),
            ("Penyembunyian Kebenaran", "Penyedia perkhidmatan tidak mendedahkan perkara penting seperti batasan perkhidmatan, masalah yang diketahui atau perubahan yang menjejaskan anda."),
        ],
    ),
    "P2": (
        "Tonggak ini menilai sama ada perkhidmatan digital melayan pengguna secara adil dan sama ada penyedia perkhidmatan bertanggungjawab atas keputusan mereka.",
        [
            ("Bias Algoritma", "Sistem automatik membuat keputusan yang tidak adil, misalnya dengan memberi layanan berbeza kepada orang dalam keadaan yang serupa kerana latar belakang mereka."),
            ("Kurang Akauntabiliti", "Penyedia perkhidmatan gagal mengambil tanggungjawab atas sesuatu masalah, menyiasat aduan atau membetulkan kesilapan."),
            ("Pelanggaran Amanah", "Penyedia perkhidmatan memungkiri janji, mengabaikan dasar sendiri atau mengetepikan kepentingan pengguna."),
        ],
    ),
    "P3": (
        "Tonggak ini menilai pilihan anda dalam mengawal penggunaan maklumat peribadi serta keyakinan anda terhadap perlindungan identiti dan rekod anda.",
        [
            ("Sikap Pasrah terhadap Privasi Digital", "Anda berasa tiada pilihan selain menerima cara perkhidmatan digital mengumpul atau menggunakan maklumat peribadi anda."),
            ("Pencerobohan Tanpa Kebenaran", "Seseorang mengakses atau berkongsi maklumat peribadi anda tanpa kebenaran, atau penyedia perkhidmatan mengumpul maklumat melebihi keperluannya."),
            ("Kecurian Identiti & Pemalsuan Data", "Seseorang menggunakan identiti anda untuk menyamar sebagai anda atau mengubah rekod peribadi anda tanpa kebenaran."),
        ],
    ),
    "P4": (
        "Tonggak ini menilai keyakinan anda bahawa perkhidmatan digital berfungsi dengan selamat dan tepat, tersedia apabila diperlukan dan dapat pulih selepas gangguan.",
        [
            ("Kerapuhan Sistem", "Masalah teknikal mudah menjejaskan perkhidmatan dan menyukarkan pemulihan fungsi pentingnya."),
            ("Gangguan Perkhidmatan yang Kerap", "Gangguan berulang menghalang anda daripada menggunakan perkhidmatan atau menyelesaikan urusan dalam talian apabila diperlukan."),
            ("Kelemahan Integriti Perisian", "Ralat perisian atau kelemahan keselamatan yang belum diperbaiki boleh menyebabkan pemprosesan maklumat yang salah atau menjejaskan keselamatan perkhidmatan."),
        ],
    ),
    "P5": (
        "Tonggak ini menilai sama ada penduduk di seluruh Sarawak mempunyai peluang yang adil untuk menggunakan perkhidmatan digital tanpa mengira lokasi, keupayaan atau pengalaman.",
        [
            ("Liputan Geografi", "Sejauh mana penduduk di bandar, luar bandar dan pedalaman boleh mendapatkan sambungan internet yang stabil dan mengakses perkhidmatan dalam talian."),
            ("Sokongan Literasi Digital", "Panduan, latihan dan bantuan praktikal yang tersedia untuk membantu orang ramai menggunakan perkhidmatan digital dengan selamat dan yakin."),
            ("Keterangkuman Golongan Terpinggir", "Sejauh mana perkhidmatan memenuhi keperluan warga emas, orang kurang upaya serta mereka yang mempunyai kemahiran digital atau akses internet yang terhad."),
        ],
    ),
}


def study_intro():
    return tr(
        "The Sarawak Tech-Trust Barometer (STTB) is a final year project at the University of Technology Sarawak. "
        "It explores how people in Sarawak experience and trust digital services. "
        "The full survey covers five pillars. Each pillar has three variables, with five statements per variable and 75 statements in total.",
        "Sarawak Tech-Trust Barometer (STTB) ialah projek tahun akhir di University of Technology Sarawak. "
        "Kajian ini meneliti pengalaman dan kepercayaan penduduk Sarawak terhadap perkhidmatan digital. "
        "Tinjauan penuh merangkumi lima tonggak. Setiap tonggak mempunyai tiga pemboleh ubah dengan lima pernyataan bagi setiap pemboleh ubah, menjadikan jumlah keseluruhan 75 pernyataan.",
    )


def study_definitions():
    guide = tr(STUDY_EN, STUDY_MS)
    for code, name in zip(survey.SURVEY_METADATA["pillars"], names()):
        summary, variables = guide[code]
        with st.expander(name):
            st.write(summary)
            for label, meaning in variables:
                st.markdown(f"**{label}**  \n{meaning}")


def about():
    title(tr("About the study", "Tentang kajian"))
    st.write(study_intro())
    study_definitions()
    with st.expander(tr("How the current score is calculated", "Cara skor semasa dikira")):
        st.write(tr("The prototype averages the five responses for each variable, then averages the three variables in each pillar. "
                    "It converts the pillar means from the 1–5 scale to 0–100 and averages the five pillar scores equally.",
                    "Prototaip mengambil purata lima jawapan bagi setiap pemboleh ubah, kemudian purata tiga pemboleh ubah bagi setiap tonggak. "
                    "Purata tonggak ditukar daripada skala 1–5 kepada 0–100. Skor keseluruhan ialah purata lima tonggak dengan pemberat yang sama."))
    with st.expander(tr("How responses are used", "Cara jawapan digunakan")):
        data_use()
    with st.expander(tr("Share the survey and get the rapid survey PDF", "Kongsi tinjauan dan dapatkan PDF tinjauan ringkas")):
        st.image(str(ASSETS / "sttb_gold_qr.png"), width=110)
        st.write("https://sarawak-tech-trust.streamlit.app")
        st.download_button(tr("Download rapid survey PDF", "Muat turun PDF tinjauan ringkas"),
                           (ASSETS / "sttb_rapid_survey.pdf").read_bytes(), "sttb_rapid_survey.pdf", "application/pdf")


def remember_answer(code, key):
    st.session_state.resident_answers[code] = st.session_state[key]


def move(step):
    st.session_state.resident_step = step


def edit_answer(step):
    st.session_state.reviewing_answer = True
    move(step)


def continue_question(next_step):
    move(len(survey.QUESTIONS) if st.session_state.pop("reviewing_answer", False) else next_step)


def choose_pillar(answers):
    total = len(survey.QUESTIONS)
    link(tr("‹  Home", "‹  Utama"), "Home", "survey_home")
    title(tr("Choose a pillar to answer", "Pilih tonggak untuk dijawab"))
    st.write(tr("Start with any pillar and switch between them as you go.",
                "Mulakan dengan mana-mana tonggak dan beralih antara tonggak bila-bila masa."))
    st.progress(len(answers) / total, text=tr(f"{len(answers)} of {total} answered",
                                             f"{len(answers)} daripada {total} dijawab"))
    with st.container(key="survey_pillar_choices"):
        for (pillar, steps), name in zip(PILLAR_STEPS.items(), names()):
            remaining = [step for step in steps if survey.QUESTIONS[step]["code"] not in answers]
            answered = len(steps) - len(remaining)
            progress = tr(f"{answered} of {len(steps)} answered",
                          f"{answered} daripada {len(steps)} dijawab")
            st.button(f"**{name}**\n\n{progress}", key=f"choose_{pillar}", width="stretch",
                      on_click=move, args=(remaining[0] if remaining else steps[0],))
    st.button(tr("Review and submit  →", "Semak dan hantar  →"), key="review_survey",
              type="primary", width="stretch", disabled=len(answers) < total,
              on_click=move, args=(total,))
    if len(answers) < total:
        st.caption(tr("Answer all five pillars to review and submit.",
                      "Jawab soalan bagi kelima-lima tonggak sebelum menyemak dan menghantar."))


def show_score(result):
    title(tr("Thank you for taking part", "Terima kasih atas penyertaan anda"))
    st.write(tr("This is a demo, so your responses were not saved.", "Ini ialah demo, jadi jawapan anda tidak disimpan.") if DEMO
             else tr("Your responses have been saved.", "Jawapan anda telah disimpan."))
    st.metric(tr("Your overall score", "Skor keseluruhan anda"), f"{result['sttb_index']:.2f} / 100")
    st.caption(tr("Original 75-item survey", "Tinjauan asal 75 item"))
    for name, score in zip(names(), result["pillar_scores"].values()):
        st.write(f"{name} · **{score:.2f} / 100**")
    link(tr("Explore survey results  →", "Terokai keputusan tinjauan  →"), "Dashboard", "after_survey")


def questionnaire(divisions, save):
    state = st.session_state
    answers = state.setdefault("resident_answers", {})
    step = state.get("resident_step")
    total = len(survey.QUESTIONS)
    with st.container(key="resident_question"):
        if state.get("resident_result"):
            show_score(state.resident_result)
            return
        if step is None:
            choose_pillar(answers)
            return
        if not state.get("reviewing_answer"):
            st.button(tr("‹  All pillars", "‹  Semua tonggak"), type="tertiary", key="all_pillars",
                      on_click=move, args=(None,))
        if step == total:
            review(answers, divisions, save)
            return
        q = survey.QUESTIONS[step]
        code = q["code"]
        steps = PILLAR_STEPS[q["pillar"]]
        position = steps.index(step)
        next_step = steps[position + 1] if position + 1 < len(steps) else None
        pillar_name = names()[list(PILLAR_STEPS).index(q["pillar"])]
        if state.get("reviewing_answer"):
            st.button(tr("‹  Back to review", "‹  Kembali ke semakan"), type="tertiary", key="survey_back",
                      on_click=continue_question, args=(None,))
        elif position:
            st.button(tr("‹  Previous question", "‹  Soalan sebelumnya"), type="tertiary",
                      key="survey_back", on_click=move, args=(steps[position - 1],))
        question_position = tr(f"Question {position + 1} of {len(steps)}",
                               f"Soalan {position + 1} daripada {len(steps)}")
        st.html(f'<div class="progress-label"><strong>{escape(pillar_name)}</strong>'
                f'<span>{question_position}</span></div>')
        title(tr(q["question"], survey.QUESTIONS_BM[code]))
        labels = tr(["Strongly disagree", "Disagree", "Neutral", "Agree", "Strongly agree"],
                    ["Sangat tidak setuju", "Tidak setuju", "Neutral", "Setuju", "Sangat setuju"])
        key = f"answer_{code}_{state.language}"
        value = st.radio(tr("How much do you agree?", "Sejauh manakah anda bersetuju?"), range(1, 6),
                         width="stretch", index=answers[code]-1 if code in answers else None,
                         format_func=lambda v: labels[v-1], key=key, on_change=remember_answer, args=(code,key))
        next_label = tr("Continue  →", "Teruskan  →")
        if state.get("reviewing_answer"):
            next_label = tr("Save and return to review  →", "Simpan dan kembali ke semakan  →")
        elif next_step is None:
            next_label = tr("Back to all pillars  →", "Kembali ke semua tonggak  →")
        st.button(next_label, key="survey_next", type="primary", width="stretch",
                  disabled=value is None, on_click=continue_question, args=(next_step,))


def remember_detail(field,key):
    st.session_state.resident_details[field] = st.session_state[key]


def review(answers, divisions, save):
    title(tr("A little about you", "Sedikit tentang anda"))
    st.write(tr("All 75 questions are answered. These details help us interpret responses across groups.",
                "Kesemua 75 soalan telah dijawab. Maklumat ini membantu kami memahami jawapan mengikut kumpulan."))
    details = st.session_state.setdefault("resident_details", {})
    fields = [
        ("age", tr("Age group","Kumpulan umur"), ["18-24","25-34","35-44","45-54","55-64","65+"], {}),
        ("gender", tr("Gender","Jantina"), ["Male","Female"], {"Male":"Lelaki","Female":"Perempuan"}),
        ("occupation", tr("Occupation","Pekerjaan"), ["Student","Civil Servant","Private Sector","Self-Employed","Retired","Unemployed"],
         dict(zip(["Student","Civil Servant","Private Sector","Self-Employed","Retired","Unemployed"],
                  ["Pelajar","Penjawat awam","Sektor swasta","Bekerja sendiri","Pesara","Tidak bekerja"]))),
        ("district", tr("Sarawak division","Bahagian Sarawak"), list(divisions)+["Others"], {"Others":"Lain-lain"})]
    for field,label,options,translations in fields:
        key = f"detail_{field}_{st.session_state.language}"
        st.selectbox(label, options, index=options.index(details[field]) if details.get(field) in options else None,
                     placeholder=tr("Choose an option","Pilih satu"), key=key,
                     format_func=lambda v,t=tr({},translations): t.get(v,v), on_change=remember_detail, args=(field,key))
    with st.expander(tr("Review your answers", "Semak jawapan anda")):
        for i,q in enumerate(survey.QUESTIONS):
            st.write(f"{i+1}. {tr(q['question'],survey.QUESTIONS_BM[q['code']])} **({answers.get(q['code'],'–')}/5)**")
            st.button(tr("Edit answer", "Ubah jawapan")+f" {i+1}", key=f"edit_{i}", on_click=edit_answer, args=(i,))
    with st.expander(tr("Read how your answers will be used","Ketahui cara jawapan anda akan digunakan")):
        data_use()
    consent = st.checkbox(tr("I agree to submit my responses for this study.","Saya bersetuju menghantar jawapan untuk kajian ini."))
    if st.button(tr("Submit my answers","Hantar jawapan saya"), key="finish_survey", type="primary", width="stretch",
                 disabled=not consent or any(details.get(f[0]) is None for f in fields)):
        result = save(details, answers)
        if result:
            st.session_state.resident_result = result
            st.rerun()


def results(conn, divisions):
    title(tr("Survey results", "Keputusan tinjauan"))
    st.write(tr("Explore how respondents rated digital services across Sarawak. Higher scores indicate more favourable responses.",
                "Terokai penilaian responden terhadap perkhidmatan digital di Sarawak. Skor lebih tinggi menunjukkan jawapan lebih positif."))
    frame = pd.read_sql_query("""
        SELECT r.district, r.age_group, r.gender, r.occupation, r.submitted_at, c.sttb_index,
               c.ps1_transparency, c.ps2_ethics, c.ps3_privacy, c.ps4_security, c.ps5_inclusion,
               s.instrument_version
        FROM respondents r JOIN computed_scores c ON c.respondent_id = r.id
        LEFT JOIN survey_responses s ON s.respondent_id = r.id
        WHERE c.sttb_index IS NOT NULL
    """, conn)
    versions = frame.instrument_version.fillna("unknown")
    version_list = list(versions.unique())
    if not version_list:
        version_list = [INSTRUMENT]
    def version_label(v):
        if v == INSTRUMENT:
            return tr("Original 75-item survey","Tinjauan asal 75 item")
        if v == RAPID_INSTRUMENT:
            return tr("Rapid 15-item survey","Tinjauan ringkas 15 item")
        if v == "unknown":
            return tr("Earlier records · version unrecorded","Rekod terdahulu · versi tidak direkodkan")
        return v
    version_labels = {v: version_label(v) for v in version_list}
    version = st.selectbox(tr("Survey version","Versi tinjauan"), version_list, format_func=version_labels.get)
    frame = frame[versions == version]
    with st.expander(tr("Filter by age, gender or occupation","Tapis mengikut umur, jantina atau pekerjaan")):
        columns = st.columns(3)
        for form,col,label in zip(columns, ["age_group","gender","occupation"],
                                  [tr("Age group","Kumpulan umur"),tr("Gender","Jantina"),tr("Occupation","Pekerjaan")]):
            selection = form.multiselect(label, sorted(frame[col].dropna().unique()), key="filter_"+col)
            if selection:
                frame = frame[frame[col].isin(selection)]
    region = st.selectbox(tr("Sarawak division","Bahagian Sarawak"), ["All",*divisions,"Others"],
                          format_func=lambda v, labels=tr({"All":"All divisions"},{"All":"Semua bahagian","Others":"Lain-lain"}): labels.get(v,v))
    cohort = frame if region=="All" else frame[frame.district==region]
    no_data = tr("No responses yet","Belum ada respons")
    st.caption(f"{version_label(version)}  ·  {len(cohort)} {tr('responses','respons')}")
    if cohort.empty:
        st.info(no_data)
    else:
        st.metric(tr("Average trust score","Purata skor kepercayaan"),f"{cohort.sttb_index.mean():.2f} / 100")
        st.dataframe(pd.DataFrame({tr("Pillar","Tonggak"): names(), tr("Score out of 100","Skor daripada 100"):
                                   cohort[SCORE_COLUMNS].mean().round(2).tolist()}), hide_index=True, width="stretch")
        trend = cohort.assign(day=pd.to_datetime(cohort.submitted_at,errors="coerce").dt.date).groupby("day").sttb_index.mean()
        if len(trend)>1:
            st.subheader(tr("Average score by submission date","Purata skor mengikut tarikh penghantaran"))
            st.line_chart(trend, y_label=tr("Score out of 100","Skor daripada 100"), color="#0F625D")
    st.subheader(tr("Explore the divisions","Terokai bahagian"))
    st.caption(tr("Select a map marker to see the response count and trust score. Grey means no responses.",
                  "Pilih penanda peta untuk melihat bilangan respons dan skor kepercayaan. Kelabu bermaksud belum ada respons."))
    center = divisions.get(region, {"lat":2.55,"lon":113.0})
    m = folium.Map(location=[center["lat"],center["lon"]],zoom_start=8 if region in divisions else 6, tiles="OpenStreetMap")
    colors = {"High Trust":"#075A51","Moderate Trust":"#368979","Low Trust":"#76BBAA","Very Low Trust":"#B9DFD5"}
    levels_ms = {"High Trust":"Kepercayaan tinggi","Moderate Trust":"Kepercayaan sederhana","Low Trust":"Kepercayaan rendah","Very Low Trust":"Kepercayaan sangat rendah"}
    for name,coords in divisions.items():
        vals = frame.loc[frame.district==name,"sttb_index"]
        summary,color = no_data,"#889795"
        if len(vals):
            score = vals.mean()
            level = survey.get_trust_level(score)["level"]
            color = colors[level]
            summary = f"{len(vals)} {tr('responses','respons')} · {score:.2f}/100 · {tr(level,levels_ms[level])}"
        tip = f"<strong>{escape(name)}</strong><br>{escape(summary)}"
        folium.CircleMarker([coords["lat"],coords["lon"]], radius=10, color=color, fill=True, fill_opacity=.75,
                            tooltip=tip, popup=tip).add_to(m)
    st_folium(m,key="division_map_"+region, height=340, use_container_width=True, returned_objects=[])
    if not frame.empty:
        with st.expander(tr("Compare divisions","Bandingkan bahagian")):
            comparison = frame.groupby("district").sttb_index.agg(["count","mean"]).sort_values("mean",ascending=False).reset_index()
            comparison.columns = [tr("Division","Bahagian"),tr("Responses","Respons"),tr("Score out of 100","Skor daripada 100")]
            st.dataframe(comparison.round(2),hide_index=True,width="stretch")

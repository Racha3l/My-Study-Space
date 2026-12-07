# My Study Space: Product Spec

This is the full plan for the app, written by the owner and organised by section.
It describes the finished version 1. We build it in small steps (see "Build order" at the bottom).

---

## Decisions so far

| Topic | Decision |
|---|---|
| Stack | Python, Flask, SQLite, HTML templates, CSS, plus plain JavaScript (no frameworks) where a feature needs it |
| Libraries | Allowed without asking first, but Claude must say which library and why each time |
| Structure | Everything belongs to a Subject, then Topic, then Subtopic |
| Saving | Everything that needs saving is autosaved, so no work goes missing |
| Dates and times | UK format: dates DD/MM/YYYY, times 24-hour clock, UK time zone |
| Flashcard algorithm | FSRS (Anki's newer algorithm), using the `fsrs` Python library with its default parameters |
| Look and feel | Clean, simple and user friendly, with some colour but not too much |
| Photo scan (AI marking) | On hold |

---

## Guiding principle

The app is about **cohesiveness** and **staying on track by seeing something through to completion**:
**learn → review → retain**. Every feature should connect to the others (through Subject → Topic → Subtopic)
and help the user finish what they started, rather than being a separate tool.

## App-wide rules

- **Subject selection:** you must add or select a subject first. Each subject then has all the sections, and everything in them belongs to that subject.
- **Autosave:** everything in this app that requires saving should be autosaved, so none of the user's work goes missing.
- **Dates and times:** dates are in the form DD/MM/YYYY and times use the 24-hour clock, all based on UK time and dates.

---

## Notes (for users to take notes)

- Notes can be renamed, organised, moved and modified.
- Notes are docs organised by Subject → Topic → Subtopic, which are folders.
- Users can create a note in the app and organise it.
- Files can be uploaded as notes and organised too.
- The date and time each note was created or uploaded is saved to it.
- The date and time each note was last opened and last edited is also saved.
- Every note has a meta-questions area, like the flashcards section does.

## Meta-questions section

- Meta-questions are questions about a question itself, such as "Why are you asking that?" or "What assumption does this rely on?"
- Organises all meta-questions into Subject → Topic → Subtopic, and by session, including the date and time each was created.
- The date and time is updated when a meta-question is edited. If only the question or only the answer was edited, save the date and time for that part.
- Easy to search: a search bar, plus folders, with search bars inside the folders too.
- **Not quizzed on their own** (decided, and reconsidered: kept). Meta-questions are for understanding,
  so they're viewed in the Meta-questions tab, not reviewed in the Quiz. Any meta-question can be
  **copied** into a Quiz deck of the user's choosing (any area and subtopic) when it's worth reviewing.
  Option kept for later if this changes: a separate Meta-questions review area with an opt-out switch
  per meta-question and "I could explain it / I couldn't" buttons.

## Quiz section (flashcards)

- For now, as basic as flashcard software, using the Anki spaced repetition algorithm. Later: more fun ways of quizzing.
- Cards can be filtered.
- Include whatever is needed to use flashcards effectively, including a way to track and visually see progress.
- **Mistakes found while blurting become flashcards here** (decided), not error log entries.
- **Blurting has its own dedicated area in the Quiz section** (decided), kept SEPARATE from the other quiz
  cards. Blurting is a focused activity done on a whiteboard, not something to do anywhere, so its cards
  are reviewed on their own, when the user is at the whiteboard, and never mixed into normal quiz reviews.

## Progress tracker

- Tracks how many questions the user gets correct (first time), separated into topics and subtopics.
- Could also use the exam specification ("spec") to make sure every skill or ability is covered.
- Measures how much depth you know about the subject by showing your accuracy and retention.
- Suggested measure (open to better, more accurate ideas): **Progression ratio = total questions correct ÷ total questions attempted**, which is the user's actual accuracy.
- **Decided: the tracker measures MASTERY, so it's built AFTER the Training ground (Phase 3)**, which
  provides the data. Error log retests and quiz/blurting reviews do NOT count towards it: retests only
  cover questions already got wrong (and repeat the same question, so they measure memory of that
  answer), and quiz/blurting show recall of facts, not applying them to unseen questions.
  Mastery rules (the Training ground must save what these need):
  1. **Marks, not just right/wrong:** progression ratio = marks scored ÷ marks available.
  2. **Correct answers count too:** every attempt is recorded (ticks as well as crosses).
  3. **First attempts only:** a second go at the same question is memory, not mastery.
  4. **A minimum number of questions** before a subtopic's ratio is shown (no 100% from one question).
  5. **Recent attempts:** a time range (e.g. last 30 days), since mastery changes.
  Retention (quiz/error log) can be shown on the tracker later, but clearly labelled and kept OUT of the ratio.

## Error log

A snapshot of a question and answer from a question set resource is added to a database set up to make sure previously incorrect questions are recalled accurately again and again.

Each question has its own **review due date**, so due error log questions can appear as a task when planning a session (see "Upcoming tasks list").

**The Error log is strictly for actual exam and practice questions** (decided), so practice on real questions is secured.
Mistakes found while blurting do NOT go here: they go to the **Quiz** section as flashcards instead.

Per question added:
- error tag (the type of error)
- trigger (a quick note to help the user remember how to answer the question correctly)
- why you got it incorrect
- the topic and subtopic
- the question
- the mark scheme answer
- the model answer

## Learning ground (where learning takes place)

- On arrival, the user sees a split screen:
  - **Left:** upload a doc, or link to a resource they want to open.
  - **Right:** create a new note, open an existing note, or open the meta-questions section, starting at "add new meta-questions and answers". This is like the flashcard meta-question tabs (a Q and an A in each tab), but larger, since it's half of the page: the meta-questions section opened on the side.
- **Taking notes from a resource** (e.g. a textbook): upload the resource, e.g. a textbook or YouTube video. Use an embedded player so the user doesn't have to leave the app. The user can have multiple sources open in tabs, and can open a new note doc or choose an existing one to add to.
- **Third option:** no notes, just the resource and the meta-questions section open.

## Resource directory

- All resources organised into Subject → Topic → Subtopic, and easy to search through.

## Different views

- **Topic view:** everything that has been done in this topic, in all sections, most recent first.
- **Subtopic view:** the same, but for a subtopic.
- **Session view:** everything that has been done in each session.

## Session section (sessions are set durations of studying)

- When you open the app and select a subject, there's a **Start study session** option in the top right of the screen. You're usually prompted to start the session planned for that day and time. If no session is set for that time, it takes you to the session section, where you can see the upcoming session and its tasks so you know what you're doing.
- When the time for a session actually comes, the button changes to **Start SUBJECT: TOPIC/SUBTOPIC session NOW**. Clicking it takes you to the first task, where a timer runs for the duration you set for that task when planning it.
- As you progress through the session, you're taken to whichever section each task needs.
- **5 minutes before the current task ends**, a brief notice on the side of the screen says what the next task is, e.g. "Upcoming: ______".
- **When a task's timer finishes**, a pop-up asks if you're ready to move on and names the next task, with **Yes** and **No**:
  - **Yes:** the app moves you to the section or view the next task needs.
  - **No:** the pop-up changes to new options: **Save and leave**; **Additional time** (+5 mins, +10 mins, or custom); or **Pause session**. Adding time updates the task's duration, shown as TASK DURATION + ADDITIONAL TIME, e.g. "25mins + 6mins(ET)".
- Both pop-ups have an **exit (×)** button, which also means save and leave. The user knows this because a loading screen shows "Save and leave in progress" for a few seconds.
- A session can be **paused** at any time with a pause button in the top left corner.
- **Skipping tasks:** tasks can be skipped at any time, which pauses that task's timer. To skip, the user must write a note saying why; the session flow then shows the task as skipped, with the reason. Skipped tasks can be revisited from the side dashboard showing the session flow by clicking the task:
  - If the task was already completed, any extra time spent on it starts a timer that's added to its duration as TASK DURATION + ADDITIONAL TIME, e.g. "25mins + 6mins(ET)".
  - If the task wasn't completed (time was left on it), the timer continues from where it left off.
- **On arrival at each task**, a notice pops up with the task name, its subtasks (objectives/to-dos) and its duration. The user has to close it for it to go away.
- During a session you can move around the app, but you're prompted to stay in the view needed for the current task.
- **Session flow:** each session has a flow, where you create tasks (and subtasks/to-dos) with scheduled breaks in between. Every task and break must have a duration, because while doing a task the app prompts you to stay in that view or section.
- During a session, the session flow is shown on a dashboard on the left side of the screen, which can be toggled open and closed.
- **Each completed session stores:** the date, actual start and end times, actual duration, and tasks completed.
- All sessions are saved and organised. Everything that happens in a session is saved and can be viewed, so the user can see exactly what they did each day.
- **Unplanned sessions:** if the user clicks the start session button and decides to create a session, they can do it in that view. A pop-up lets them create the session, then start it now or schedule it.
- When viewing sessions (past, future, or in progress: started but not finished), make it clear what each task was and what was done. The user should be able to see, for example, the notes and resources opened, the sets of questions completed from a resource (including which were correct and incorrect), the mark total, the cues, the meta-questions, etc.

### Upcoming tasks list (added later by the owner)

- When creating a session, show a list of **upcoming tasks and their due dates**, sorted with the **earliest due date first**.
- The user can pick tasks from this list and **schedule them as tasks in the session** (with a duration, like any other session task).
- **Where the tasks come from** (decided): things the app already knows are due, for example:
  - **Subtopic reviews** due (one task per subtopic, with its review date)
  - **Error log reviews** due that day, shown as one task with the **number of questions to review** (e.g. "Error log: 6 questions")
  - **Quiz (flashcard) reviews** due that day, shown as one task with the **number of cards to review** (e.g. "Quiz: 24 cards")
  - This means the **error log needs its own review schedule** (a due date for each question), not just a list.
- **The user can also type in their own tasks** (decided), but in keeping with the guiding principle they
  should fit into the learn → review → retain cycle rather than being a separate to-do list.
  Suggested (to confirm when building): each typed task is linked to a topic/subtopic and has a due date,
  so it shows in that topic's and subtopic's past work, and its completion is tracked.
- **Once a task is scheduled into a session, it's removed from the upcoming tasks list** (decided).
  - If it's **completed** in that session, it stays off the list and is recorded with the session.
  - If it **isn't completed** in that session (skipped, session ended early, or not reached), it **rejoins the
    upcoming tasks list** with its original due date, so nothing is forgotten.
- **Overdue tasks** (decided): a task whose due date has passed is **marked in red** and shown **at the top of the
  list**, above tasks that aren't overdue yet (the most overdue first).

## Schedule and planning section

- See the sessions planned for each day, like a schedule, including timings. Sessions are timeboxes.
- Views: full month calendar, bi-weekly, weekly and daily.
- The schedule records all planned and completed sessions. All sessions are timed and have tasks, with durations for the session and for each task.
- Unplanned sessions are added to the schedule automatically when they're created.

---

## Training ground: Journey 1 (kept as the owner wrote it)

(Notes: What do they call this in sofware dev?) → A **user journey** / **user flow**. Written as numbered steps between the user and the system, it's close to a **use case**.
(Idea: This can be an additional section, call it the training ground)

1. [USER] Uploads a pdf with a set of questions and the answers (if its combined into one pdf type the pages that the questions go up to and the pages that the answers go up to) OR uploads 2 pdfs where one includes the set of questions and the other includes the answers  - this is a question set type of resource which is either in the category of pratice question set or exam question set
2. [COMPUTER] Forms a split screen of the questions on left side and the (mark scheme) answers on the right side
   * the sides can be switched based on user discretion
   * on the answer pdf there is a box to cover the content which can be adjusted and then frozen so it doesnt move but the begining of the box can move up and down when the user moves it using their mouse
   * so the user can see the answer corresponding to the question number they are on and know when to stop moving the top of the box down so they dont see the answer to questions they are not on yet
   * [CON: The user can only view the answers chronologically thus can only answer the questions chronologically] [FIX: Once the answer pdf is uploaded, when the user gets to the split screen window, each question is divided into tabs on the answer side of the screen (even sub questions like a,i,ii so the user can just select which question they want the answer to]
   * [ADDITIONAL FEATURES if FIX is added:
      * Notes box: Users can write notes under each answer in the each answer tab that will be saved and can be revisited
      * Cue box: Users can add a card to the quiz section where they can add a front, back and this should include a dropdown of where to put it in the quiz section so its organised in the correct place
      * Model answer box: User must write the model answer of the question when they get it incorrect and this is saved to the question in that resource and can be viewed
      * Meta questions box: same as in the question side
3. [USER] Scrolls through the pdf answering one question at a time [OR if FIX is added] can answer whichever question they would like
4. [UPDATE TO 2) ] For the question side screen each question should be in tabs like the answer side also, so users can select which Question they want to anwer.
   * There should be an option to change from the tab view of the questions to the normal pdf so the user can scroll through the doc like normal
   * For each question in when the tab is selected there should be section like in the answer tabs
      * Notes Section: to write notes
      * Meta-questions: Questions about a question itself—such as Why are you asking that? or What assumption does this rely on? (add this as an i - when user hovers mouse on this i they see this explanation)
         * For the Meta-questions you should be able to add them where you type one in and then there is an empty answer box that you can revisit later, then add another so they look like a list of questions in seperate subtabs
         * There should be a button to add meta-questions as cues (option 1 - added to a flashcard dec custom made for ONLY meta-questions or option 1: any flashcard dec)
5. [USER] There is a tick or cross button in each answer tab next to the answer, where the user can click it after revealing the answer (make sure the user cannot move on without clicking the tick or cross)
   * [COMPUTER] If the cross is selected the question is incorrect
      * incorrect questions get added as a new entry to the error log
   * [COMPUTER] If the tick is selected the question is correct
      * correct questions get added to progress tracker
   * The user can only move on when :
      * A tick or cross is selected
      * There are answers to all meta-questions
      * If its a cross there must be at least one cue added
      * If it is a cross there must be some text written in the model answer box or a file of the model answer uploaded
6. [UPDATE] All cues, meta-questions and answers are saved to that resource and the corresponding session and can be revisted
   * So if a previously worked through resource is opened then you can see all the data inclduding date and time it was edited

**Note on splitting PDFs into question tabs:** a computer can't reliably detect where each question (e.g. 3(a)(ii)) starts in a PDF. Version 1 will have the user say which pages each question is on when uploading.

---

## Blurting (existing idea, not covered above)

- The user blurts on a physical whiteboard, not in the app.
- The app shows the subtopic's notes to compare against manually, then the user picks a new Red/Amber/Green tag, which recalculates the next review date.
- Anything missed or wrong while blurting is turned into **flashcards in the Quiz section** (not the Error log).
- Review gaps: new subtopics are due the next day; after that, Red = 1 day, Amber = 3 days, Green = 7 days (set in settings.py).
- The Red/Amber/Green subtopic table lives in the Blurting tab (decided in Phase 7; the separate Subtopic review tab was removed).

## Photo scan: ON HOLD

Upload a photo of a whiteboard blurt, compare it with saved notes using a vision AI API, and turn the percentage into R/A/G (80%+ Green, 50-79% Amber, below 50% Red). Don't build until the owner asks. Ask which API to use first.

---

## Arrival and learning frameworks (added by the owner, after Phase 5)

Each number in a journey is a **single page**, e.g. 2 is the next page after 1.

### Journey: On arrival into the app

1. **The user's name**
   - The app asks the user their name; the user types it in and it's saved.
   - Every time the user enters the app from then on, they're greeted with "Hello, USER'S NAME".
2. **The user is greeted**
   - "Hello, USER'S NAME"
   - **Skip 1:** if this isn't the user's first time in the app, skip page 1. The app is personal to the
     owner for now, so the owner's name, Rachael, is used as the user's name.
3. **The user chooses a learning framework** (three options, each with its own separate view/page):
   - **Core:** formal study to build foundations, e.g. A-levels, SATs, university courses.
   - **Skill:** learning a skill to build capability, e.g. programming, electronics, languages.
   - **Explore:** the pursuit of knowledge by following interest and curiosity, e.g. game theory,
     blockchain, economics, philosophy, history.

Note: Core is being built now. Parts of Core's features will be reused in Skill and Explore.

### Journey: Core set up

1. **The Core page opens**
   - This happens when Core is chosen on page 3 of the arrival journey.
   - The page has a brief description and the option to add a subject the user is studying for.
2. **Adding a subject and its info.** The user must add:
   - **Subject name** (e.g. Maths, Biology)
   - **Course type** (e.g. A-Levels, GCSEs, SATs, University level)
   - **Awarding body** (the university's name, or the exam board: AQA, Edexcel, CAIE, Edexcel International,
     etc.). When SATs is chosen, this defaults to the College Board. This field can be confusing, so it has an
     ⓘ button with a brief explanation.
3. **Selecting a subject in Core**
   - The user can change the colours of the UI used in each subject, so each subject feels like its own
     environment.
   - Once they've done this, they can start (or, if colours were already chosen, continue) learning in Core.

---

## Build order

Each phase is split into small steps. Each step gets a plan, is approved, built, tested, and explained before the next one starts.

| Phase | What |
|---|---|
| 0. Foundations | Subjects, topics and subtopics; choose a subject on entry; UK date/time formatting |
| 1. Core content | Notes (folders, create, upload, rename, move), meta-questions, error log, flashcards with spaced repetition, filters and progress |
| 2. Overview | Progress tracker (accuracy), resource directory, topic and subtopic views, search |
| 3. Training ground | Journey 1: question sets, tick/cross, cues, model answers |
| 4. Learning ground | Split screen: resources on one side, notes and meta-questions on the other |
| 5. Sessions and schedule | Planning, timers, pop-ups, session flow, calendar views |
| 6. Arrival and Core | Name and greeting, choosing a framework (Core / Skill / Explore), Core set up: subjects with course type and awarding body, a colour theme per subject |
| 7. Blurting | Blurting tab (due today + every subtopic's R/A/G), blurting a subtopic (blurt, compare with notes and meta-questions, choose R/A/G), missed things become Blurting flashcards, blurt history |
| Later | Photo scan, more fun quiz modes |

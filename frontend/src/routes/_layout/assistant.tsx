import { createFileRoute } from "@tanstack/react-router"
import { useState } from "react"
import { useVoiceCommand } from "@/hooks/useAssistant"
import useAuth from "@/hooks/useAuth"
import { useLiveVoiceAgent } from "@/hooks/useLiveVoiceAgent"
import { useFocusTimer } from "@/hooks/useFocusTimer"

type ConversationMessage = {
  id: number
  role: "user" | "assistant"
  text: string
}

function firstName(fullName?: string | null): string {
  return fullName?.trim().split(/\s+/)[0] || "there"
}

export const Route = createFileRoute("/_layout/assistant")({
  component: AssistantPage,
  head: () => ({ meta: [{ title: "Assistant - Cadence" }] }),
})

function AssistantPage() {
  const { user } = useAuth()
  const [message, setMessage] = useState("")
  const [statusMessage, setStatusMessage] = useState("")
  const [history, setHistory] = useState<ConversationMessage[]>([])
  const command = useVoiceCommand()
  const focusTimer = useFocusTimer()
  const name = firstName(user?.full_name)
  const voice = useLiveVoiceAgent({
    onPartialTranscript: setMessage,
    onFinalTranscript: (text) => {
      setHistory((current) => [
        ...current,
        { id: Date.now(), role: "user", text },
      ])
    },
    onReply: (text) => {
      setHistory((current) => [
        ...current,
        { id: Date.now(), role: "assistant", text },
      ])
    },
    onError: setStatusMessage,
  })

  const sendCommand = async (text: string) => {
    const transcript = text.trim()
    if (!transcript || command.isPending || focusTimer.isPending || focusTimer.isLoading) return
    setStatusMessage("")
    setHistory((current) => [
      ...current,
      { id: Date.now(), role: "user", text: transcript },
    ])
    setMessage("")

    if (/\bprotect\s+2\s*h(?:ours?)?\s+deep\s+work\b/i.test(transcript)) {
      if (focusTimer.data?.status === "active") {
        setHistory((current) => [
          ...current,
          {
            id: Date.now() + 1,
            role: "assistant",
            text: "A focus session is already active. Complete or reset it before starting another.",
          },
        ])
        return
      }

      try {
        await focusTimer.startSession({ targetMinutes: 120 })
        setHistory((current) => [
          ...current,
          {
            id: Date.now() + 1,
            role: "assistant",
            text: "Your 2-hour deep-work focus timer has started.",
          },
        ])
      } catch (error) {
        setStatusMessage(
          error instanceof Error
            ? error.message
            : "Could not start your focus timer. Please try again.",
        )
      }
      return
    }

    try {
      const result = await command.mutateAsync({ transcript })
      const changedTasks =
        result.created_tasks.length + result.updated_tasks.length
      const taskNote = changedTasks
        ? ` Updated ${changedTasks} task${changedTasks === 1 ? "" : "s"}.`
        : ""
      setHistory((current) => [
        ...current,
        {
          id: Date.now() + 1,
          role: "assistant",
          text: `${result.reply_text}${taskNote} (${result.source})`,
        },
      ])
    } catch (error) {
      setStatusMessage(
        error instanceof Error
          ? error.message
          : "Could not send your request to Cadence.",
      )
    }
  }

  const submitCommand = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    void sendCommand(message)
  }

  const runQuickCommand = (text: string) => {
    setMessage(text)
    void sendCommand(text)
  }

  const toggleVoice = () => {
    if (voice.state === "speaking") {
      voice.interrupt()
    } else if (voice.isMicActive) {
      voice.stop()
    } else {
      void voice.start()
    }
  }

  const voiceStateLabel = {
    idle: "Voice ready",
    listening: "Listening",
    thinking: "Thinking",
    speaking: "Speaking · tap mic to interrupt",
    error: "Voice unavailable · type your request",
  }[voice.state]

  return (
    <div className="flex flex-col gap-2xl">
      <header className="flex flex-col gap-lg">
        <section className="cadence-hero-gradient flex flex-wrap items-center justify-between gap-xl rounded-xl border border-outline-variant p-2xl shadow-sm">
          <div className="flex items-center gap-xl">
            <div
              className="relative flex h-20 w-20 shrink-0 items-center justify-center"
              aria-hidden="true"
            >
              <span className="relative flex h-16 w-16 items-center justify-center rounded-full border border-outline-variant bg-primary-container shadow-sm">
                <svg viewBox="0 0 80 80" className="h-14 w-14">
                  <defs>
                    <radialGradient
                      id="assistantHeroOrb"
                      cx="34%"
                      cy="28%"
                      r="72%"
                    >
                      <stop offset="0%" stopColor="#E6EEFF" />
                      <stop offset="48%" stopColor="#8CB0FF" />
                      <stop offset="100%" stopColor="#2854E0" />
                    </radialGradient>
                  </defs>
                  <circle
                    cx="40"
                    cy="40"
                    r="34"
                    fill="url(#assistantHeroOrb)"
                  />
                  <ellipse
                    cx="30"
                    cy="24"
                    rx="11"
                    ry="5"
                    transform="rotate(-22 30 24)"
                    fill="#fff"
                    fillOpacity="0.55"
                  />
                  <circle cx="31" cy="39" r="3.4" fill="#161F3D" />
                  <circle cx="30" cy="37.8" r="1.1" fill="#fff" />
                  <circle cx="49" cy="39" r="3.4" fill="#161F3D" />
                  <circle cx="48" cy="37.8" r="1.1" fill="#fff" />
                  <path
                    d="M34 48C36.5 51 43.5 51 46 48"
                    stroke="#161F3D"
                    strokeWidth="2.4"
                    strokeLinecap="round"
                    fill="none"
                  />
                </svg>
              </span>
              <span className="absolute bottom-1 right-1 h-3.5 w-3.5 rounded-full border-2 border-surface-container-lowest bg-success" />
            </div>
            <div className="flex flex-col gap-xs">
              <span className="inline-flex self-start items-center gap-xs rounded-full bg-primary-container px-md py-xs font-label text-label-sm text-on-primary-container">
                <span className="h-2 w-2 rounded-full bg-success" />
                Ready · Task and plan assistant
              </span>
              <h1 className="font-display text-display-lg text-on-surface">
                Cadence Assistant
              </h1>
              <p className="font-body text-body-md text-on-surface-variant">
                Ready when you are, {name}. Ask for task help or a daily plan.
              </p>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-sm">
            <button
              type="button"
              onClick={() => runQuickCommand("Plan my afternoon")}
              disabled={command.isPending || focusTimer.isPending || focusTimer.isLoading}
              className="rounded-full bg-primary px-lg py-sm font-label text-label-md text-on-primary transition-colors hover:bg-violet-accent disabled:opacity-60"
            >
              Plan my afternoon
            </button>
            <button
              type="button"
              onClick={() => runQuickCommand("Protect 2h deep work")}
              disabled={command.isPending || focusTimer.isPending || focusTimer.isLoading}
              className="rounded-full border border-outline-variant bg-surface-container-lowest px-lg py-sm font-label text-label-md text-on-surface transition-colors hover:bg-primary-container disabled:opacity-60"
            >
              Protect 2h deep work
            </button>
          </div>
        </section>
      </header>

      <section className="grid grid-cols-1 items-start gap-xl lg:grid-cols-12">
        <div className="flex flex-col gap-xl lg:col-span-5">
          <article className="flex flex-col gap-md rounded-xl border border-outline-variant bg-surface-container-lowest p-2xl shadow-sm">
            <h2 className="font-title text-title-lg text-on-surface">
              Active capabilities
            </h2>
            <ul className="flex flex-col gap-sm">
              {[
                [
                  "Capacity-aware planning",
                  "Schedules active tasks into your daily focus capacity",
                ],
                [
                  "Priority recommendations",
                  "Ranks tasks by priority, due date, and your goals",
                ],
                [
                  "Task management",
                  "Create, update, list, and complete your tasks",
                ],
              ].map(([title, description]) => (
                <li
                  key={title}
                  className="flex items-center justify-between gap-md rounded-md bg-surface-container-low p-md"
                >
                  <div className="flex flex-col">
                    <span className="font-title text-title-sm text-on-surface">
                      {title}
                    </span>
                    <span className="font-body text-body-sm text-on-surface-variant">
                      {description}
                    </span>
                  </div>
                  <span className="rounded-full bg-success-container px-md py-xs font-label text-label-sm text-on-success-container">
                    On
                  </span>
                </li>
              ))}
            </ul>
          </article>

          <article className="flex flex-col gap-md rounded-xl border border-outline-variant bg-surface-container-lowest p-2xl shadow-sm">
            <h2 className="font-title text-title-lg text-on-surface">
              Integration status
            </h2>
            <ul className="flex flex-col gap-sm">
              {["Google Calendar", "Slack", "Linear", "Notion"].map(
                (integration) => (
                  <li
                    key={integration}
                    className="flex items-center justify-between gap-md rounded-md bg-surface-container-low p-md"
                  >
                    <span className="font-title text-title-sm text-on-surface">
                      {integration}
                    </span>
                    <span className="rounded-full bg-surface-container-low px-md py-xs font-label text-label-sm text-on-surface-variant">
                      Not connected
                    </span>
                  </li>
                ),
              )}
            </ul>
          </article>
        </div>

        <article className="flex flex-col justify-between gap-lg rounded-xl border border-outline-variant bg-surface-container-lowest p-2xl shadow-sm lg:col-span-7">
          <div className="flex flex-col gap-md">
            <header className="flex items-center justify-between gap-md">
              <h2 className="font-title text-title-lg text-on-surface">
                Agentic interaction history
              </h2>
              <span className="rounded-full bg-primary-container px-md py-xs font-label text-label-sm text-on-primary-container">
                Today
              </span>
            </header>
            <div
              aria-live="polite"
              className="flex max-h-[440px] min-h-48 flex-col gap-md overflow-y-auto"
            >
              {history.length ? (
                history.map((item) => (
                  <div
                    key={item.id}
                    className={
                      item.role === "user"
                        ? "max-w-[80%] self-end rounded-lg rounded-br-sm bg-primary px-lg py-md text-on-primary"
                        : "flex w-full flex-col gap-sm self-start rounded-lg rounded-bl-sm border border-outline-variant bg-surface-container-low p-lg"
                    }
                  >
                    <p
                      className={`font-body text-body-md ${
                        item.role === "assistant" ? "text-on-surface" : ""
                      }`}
                    >
                      {item.text}
                    </p>
                  </div>
                ))
              ) : (
                <p className="font-body text-body-sm text-on-surface-variant">
                  Your assistant activity will appear here.
                </p>
              )}
              {voice.state === "listening" && message && (
                <p className="self-end rounded-lg bg-primary-container px-lg py-md font-body text-body-md text-on-primary-container">
                  {message}
                </p>
              )}
            </div>
          </div>

          <form
            onSubmit={submitCommand}
            className="flex items-center gap-xs rounded-lg border border-outline-variant bg-surface-container-low py-sm pl-lg pr-sm shadow-sm"
          >
            <input
              type="text"
              value={message}
              onChange={(event) => setMessage(event.target.value)}
              placeholder="Instruct Cadence or ask about recent actions..."
              aria-label="Instruct Cadence"
              className="w-full border-0 bg-transparent p-0 font-body text-body-md text-on-surface placeholder:text-on-surface-variant focus:outline-none focus:ring-0"
            />
            <button
              type="button"
              id="assistant-voice-input"
              aria-label={
                voice.isMicActive ? "Stop voice input" : "Voice input"
              }
              onClick={toggleVoice}
              className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-primary-container text-primary"
            >
              <span className="material-symbols-outlined text-[18px]">
                {voice.state === "speaking"
                  ? "stop"
                  : voice.isMicActive
                    ? "graphic_eq"
                    : "mic"}
              </span>
            </button>
            <button
              type="submit"
              aria-label="Send message"
              disabled={!message.trim() || command.isPending}
              className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-primary text-on-primary disabled:opacity-50"
            >
              <span className="material-symbols-outlined text-[18px]">
                arrow_upward
              </span>
            </button>
          </form>
          <p
            className="font-body text-body-sm text-priority-high"
            role={statusMessage ? "alert" : "status"}
            aria-live="polite"
          >
            {statusMessage || voiceStateLabel}
          </p>
        </article>
      </section>
    </div>
  )
}

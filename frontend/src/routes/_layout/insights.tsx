import { useQuery } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"
import { CalendarDays } from "lucide-react"
import { useMemo, useState } from "react"

import type { TaskPublic } from "@/client"
import { client } from "@/client/client.gen"
import { useAnalyticsOverview } from "@/hooks/useAnalytics"
import type { FocusSession } from "@/hooks/useFocusTimer"
import { useTasks } from "@/hooks/useTasks"

const RANGE_OPTIONS = [
  { label: "This week", days: 7 },
  { label: "This month", days: 30 },
  { label: "Quarter", days: 90 },
] as const

function isFocusSession(value: unknown): value is FocusSession {
  if (typeof value !== "object" || value === null) return false
  return (
    "id" in value &&
    typeof value.id === "string" &&
    "target_seconds" in value &&
    typeof value.target_seconds === "number" &&
    "elapsed_seconds" in value &&
    typeof value.elapsed_seconds === "number" &&
    "created_at" in value &&
    typeof value.created_at === "string"
  )
}

function InsightsPage() {
  const [days, setDays] = useState<number>(7)
  const overviewQuery = useAnalyticsOverview()
  const tasksQuery = useTasks({ page_size: 100 })
  const sessionsQuery = useQuery({
    queryKey: ["focus-sessions", 200],
    queryFn: async () => {
      const response = await client.get({
        url: "/api/v1/timer/sessions?limit=200",
      })
      if (
        response.error ||
        !Array.isArray(response.data) ||
        !response.data.every(isFocusSession)
      ) {
        throw new Error("Could not load focus sessions.")
      }
      return response.data
    },
  })

  const tasks: TaskPublic[] = tasksQuery.data?.data ?? []
  const sessions = sessionsQuery.data ?? []
  const habitStreak = useMemo(() => {
    const completedDays = new Set(
      tasks
        .filter((task) => task.status === "done" && task.completed_at)
        .map((task) => {
          const completed = new Date(task.completed_at as string)
          return `${completed.getFullYear()}-${completed.getMonth()}-${completed.getDate()}`
        }),
    )
    const cursor = new Date()
    cursor.setHours(0, 0, 0, 0)
    const todayKey = `${cursor.getFullYear()}-${cursor.getMonth()}-${cursor.getDate()}`
    if (!completedDays.has(todayKey)) cursor.setDate(cursor.getDate() - 1)

    let streak = 0
    while (true) {
      const key = `${cursor.getFullYear()}-${cursor.getMonth()}-${cursor.getDate()}`
      if (!completedDays.has(key)) break
      streak += 1
      cursor.setDate(cursor.getDate() - 1)
    }
    return streak
  }, [tasks])
  const focusStats = useMemo(() => {
    const now = Date.now()
    const cutoff = now - days * 24 * 60 * 60 * 1000
    const selected = sessions.filter((session) => {
      const createdAt = new Date(session.created_at).getTime()
      return (
        Number.isFinite(createdAt) && createdAt <= now && createdAt >= cutoff
      )
    })
    return {
      sessions: selected,
      elapsedSeconds: selected.reduce(
        (total, session) => total + session.elapsed_seconds,
        0,
      ),
      targetSeconds: selected.reduce(
        (total, session) => total + session.target_seconds,
        0,
      ),
    }
  }, [days, sessions])

  const focusBars = useMemo(() => {
    const start = new Date()
    start.setHours(0, 0, 0, 0)
    start.setDate(start.getDate() - (days - 1))
    const bucketSize = days / 7
    const buckets = Array.from({ length: 7 }, () => 0)
    focusStats.sessions.forEach((session) => {
      const sessionDate = new Date(session.created_at)
      sessionDate.setHours(0, 0, 0, 0)
      const offset = Math.floor(
        (sessionDate.getTime() - start.getTime()) / 86_400_000,
      )
      if (offset < 0 || offset >= days) return
      const index = Math.min(6, Math.floor(offset / bucketSize))
      buckets[index] += session.elapsed_seconds
    })
    const maxHours = Math.max(1, ...buckets.map((seconds) => seconds / 3600))
    return buckets.map((seconds, index) => {
      const date = new Date(start)
      date.setDate(
        start.getDate() +
          Math.min(days - 1, Math.floor((index + 0.5) * bucketSize)),
      )
      return {
        hours: seconds / 3600,
        height: Math.round((seconds / 3600 / maxHours) * 92),
        label:
          days === 7
            ? date.toLocaleDateString(undefined, { weekday: "short" })
            : date.toLocaleDateString(undefined, {
                month: "numeric",
                day: "numeric",
              }),
        active: seconds > 0,
      }
    })
  }, [days, focusStats.sessions])

  const priorityRates = useMemo(() => {
    return [
      { label: "High Priority", priorities: ["high", "urgent"] },
      { label: "Medium Priority", priorities: ["medium"] },
      { label: "Low Priority", priorities: ["low"] },
    ].map(({ label, priorities }) => {
      const matching = tasks.filter((task) =>
        priorities.includes(task.priority ?? ""),
      )
      const completed = matching.filter((task) => task.status === "done").length
      return {
        label,
        percent: matching.length
          ? Math.round((completed / matching.length) * 100)
          : 0,
      }
    })
  }, [tasks])

  const totalTasks = overviewQuery.data?.total_tasks ?? 0
  const completedTasks = overviewQuery.data?.completed_tasks ?? 0
  const completionRate = totalTasks
    ? Math.round((completedTasks / totalTasks) * 100)
    : 0
  const deepWorkRatio = focusStats.targetSeconds
    ? Math.min(
        100,
        Math.round(
          (focusStats.elapsedSeconds / focusStats.targetSeconds) * 100,
        ),
      )
    : null
  const hasError =
    overviewQuery.isError || tasksQuery.isError || sessionsQuery.isError

  return (
    <div className="flex flex-col gap-2xl">
      <header className="flex flex-col gap-lg">
        <div className="flex flex-wrap items-end justify-between gap-lg">
          <div className="flex flex-col gap-xs">
            <h1 className="font-display text-display-lg text-on-surface text-balance">
              Productivity <span className="text-primary">insights.</span>
            </h1>
            <p className="font-body text-body-lg text-on-surface-variant">
              Focus trends, habit consistency, and completion velocity
            </p>
          </div>
          <div className="inline-flex items-center gap-xs rounded-full border border-outline-variant bg-surface-container-lowest p-xs shadow-sm">
            {RANGE_OPTIONS.map((option) => (
              <button
                key={option.days}
                type="button"
                aria-pressed={days === option.days}
                onClick={() => setDays(option.days)}
                className={`rounded-full px-lg py-sm font-label text-label-md transition-colors ${
                  days === option.days
                    ? "bg-primary text-on-primary"
                    : "text-on-surface-variant hover:bg-surface-container-low"
                }`}
              >
                {option.label}
              </button>
            ))}
          </div>
        </div>
      </header>

      {hasError && (
        <p className="font-body text-body-sm text-priority-high" role="alert">
          Could not load all insights.{" "}
          {overviewQuery.error?.message ||
            tasksQuery.error?.message ||
            sessionsQuery.error?.message}
        </p>
      )}
      {(overviewQuery.isLoading ||
        tasksQuery.isLoading ||
        sessionsQuery.isLoading) && (
        <p
          className="font-body text-body-sm text-on-surface-variant"
          role="status"
        >
          Loading your insights…
        </p>
      )}

      <section
        aria-label="Key productivity metrics"
        className="grid grid-cols-1 gap-xl sm:grid-cols-2 lg:grid-cols-4"
      >
        <article className="flex flex-col justify-between gap-sm rounded-xl border border-outline-variant bg-surface-container-lowest p-2xl shadow-sm">
          <span className="font-body text-body-md text-on-surface-variant">
            Focus time
          </span>
          <span className="font-display text-display-lg-mobile tabular-nums text-on-surface">
            {(focusStats.elapsedSeconds / 3600).toFixed(1)} hrs
          </span>
          <span className="self-start rounded-full bg-success-container px-md py-xs font-label text-label-sm text-on-success-container">
            Logged focus sessions
          </span>
        </article>
        <article className="flex flex-col justify-between gap-sm rounded-xl border border-outline-variant bg-surface-container-lowest p-2xl shadow-sm">
          <span className="font-body text-body-md text-on-surface-variant">
            Habit streak
          </span>
          <span className="font-display text-display-lg-mobile tabular-nums text-primary">
            {habitStreak} {habitStreak === 1 ? "day" : "days"}
          </span>
          <span className="self-start rounded-full bg-primary-container px-md py-xs font-label text-label-sm text-on-primary-container">
            Consecutive days with completed tasks
          </span>
        </article>
        <article className="flex flex-col justify-between gap-sm rounded-xl border border-outline-variant bg-surface-container-lowest p-2xl shadow-sm">
          <span className="font-body text-body-md text-on-surface-variant">
            Task completion
          </span>
          <span className="font-display text-display-lg-mobile tabular-nums text-on-surface">
            {completionRate}%
          </span>
          <span className="font-body text-body-sm tabular-nums text-on-surface-variant">
            {completedTasks} of {totalTasks} completed
          </span>
        </article>
        <article className="flex flex-col justify-between gap-sm rounded-xl border border-outline-variant bg-surface-container-lowest p-2xl shadow-sm">
          <span className="font-body text-body-md text-on-surface-variant">
            Deep work ratio
          </span>
          <span className="font-display text-display-lg-mobile tabular-nums text-on-surface">
            {deepWorkRatio === null ? "No data yet" : `${deepWorkRatio}%`}
          </span>
          <span className="font-body text-body-sm text-on-surface-variant">
            {deepWorkRatio === null
              ? "Complete focus sessions to see a ratio"
              : "Completed focus-session time"}
          </span>
        </article>
      </section>

      <section className="grid grid-cols-1 items-stretch gap-xl lg:grid-cols-12">
        <article className="flex flex-col justify-between gap-lg rounded-xl border border-outline-variant bg-surface-container-lowest p-2xl shadow-sm lg:col-span-7">
          <header className="flex items-center justify-between gap-md">
            <div>
              <h2 className="font-title text-title-lg text-on-surface">
                Focus time trends
              </h2>
              <p className="font-body text-body-sm text-on-surface-variant">
                {days === 7
                  ? "Daily focus time logged across the week"
                  : "Focus time grouped across the selected period"}
              </p>
            </div>
            <span className="rounded-full bg-primary-container px-md py-xs font-label text-label-sm tabular-nums text-on-primary-container">
              Avg{" "}
              {(focusStats.elapsedSeconds / 3600 / Math.max(1, days)).toFixed(
                1,
              )}
              h / day
            </span>
          </header>
          {focusStats.elapsedSeconds === 0 ? (
            <div className="flex h-52 flex-col items-center justify-center gap-sm text-center text-on-surface-variant">
              <CalendarDays className="size-5" />
              <p className="font-body text-body-sm">
                Focus-time trends appear after you complete timer sessions.
              </p>
            </div>
          ) : (
            <div className="grid h-52 grid-cols-7 items-end gap-md pt-lg">
              {focusBars.map((bar, index) => (
                <div
                  key={`${bar.label}-${index}`}
                  className="flex h-full flex-col items-center justify-end gap-xs"
                >
                  <span
                    className={`font-label text-label-sm tabular-nums ${
                      bar.active ? "text-primary" : "text-on-surface-variant"
                    }`}
                  >
                    {bar.hours.toFixed(1)}h
                  </span>
                  <div
                    className={`w-full max-w-[44px] rounded-lg ${
                      bar.active ? "bg-violet-accent" : "bg-primary-container"
                    }`}
                    style={{ height: `${bar.height}%` }}
                  />
                  <span
                    className={`font-label text-label-sm ${
                      bar.active ? "text-on-surface" : "text-on-surface-variant"
                    }`}
                  >
                    {bar.label}
                  </span>
                </div>
              ))}
            </div>
          )}
        </article>

        <article className="flex flex-col justify-between gap-lg rounded-xl border border-outline-variant bg-surface-container-lowest p-2xl shadow-sm lg:col-span-5">
          <header className="flex items-center justify-between gap-md">
            <h2 className="font-title text-title-lg text-on-surface">
              Habit streaks
            </h2>
            <span className="rounded-full bg-success-container px-md py-xs font-label text-label-sm text-on-success-container">
              No habit data
            </span>
          </header>
          <p className="font-body text-body-sm text-on-surface-variant">
            Habit tracking is not available yet.
          </p>
        </article>
      </section>

      <section className="flex flex-col gap-lg rounded-xl border border-outline-variant bg-surface-container-lowest p-2xl shadow-sm">
        <header className="flex items-center justify-between gap-md">
          <h2 className="font-title text-title-lg text-on-surface">
            Task completion rates by priority
          </h2>
          <span className="font-body text-body-sm text-on-surface-variant">
            Based on saved tasks
          </span>
        </header>
        <div className="grid grid-cols-1 gap-lg md:grid-cols-3">
          {priorityRates.map((item, index) => (
            <div
              key={item.label}
              className="flex flex-col gap-sm rounded-md bg-surface-container-low p-lg"
            >
              <div className="flex items-center justify-between">
                <span
                  className={`rounded-full px-md py-xs font-label text-label-sm ${
                    index === 0
                      ? "bg-error-container text-on-error-container"
                      : index === 1
                        ? "bg-warning-container text-on-warning-container"
                        : "bg-primary-container text-on-primary-container"
                  }`}
                >
                  {item.label}
                </span>
                <span className="font-headline text-headline-md tabular-nums text-on-surface">
                  {item.percent}%
                </span>
              </div>
              <div
                className="h-2 w-full overflow-hidden rounded-full bg-surface-container-high"
                role="progressbar"
                aria-label={`${item.label} completion rate`}
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={item.percent}
              >
                <div
                  className={`h-full rounded-full ${
                    index === 0
                      ? "bg-primary"
                      : index === 1
                        ? "bg-violet-accent"
                        : "bg-secondary"
                  }`}
                  style={{ width: `${item.percent}%` }}
                />
              </div>
            </div>
          ))}
        </div>
      </section>
    </div>
  )
}

export const Route = createFileRoute("/_layout/insights")({
  component: InsightsPage,
  head: () => ({ meta: [{ title: "Insights - Cadence" }] }),
})

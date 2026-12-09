import { useMutation, useQueryClient } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"
import {
  type ChangeEvent,
  type FormEvent,
  useEffect,
  useRef,
  useState,
} from "react"
import { toast } from "sonner"

import { UsersService, type UserUpdateMe } from "@/client"
import { client } from "@/client/client.gen"
import { useTheme } from "@/components/theme-provider"
import useAuth from "@/hooks/useAuth"
import {
  type NotificationPreferencesUpdate,
  type ThemeName,
  useProfile,
  useUpdateProfile,
} from "@/hooks/useProfile"

type PreferenceKey = "morningBriefing" | "timerAlerts" | "quietHours"

const notificationOptions: {
  key: PreferenceKey
  title: string
  description: string
}[] = [
  {
    key: "morningBriefing",
    title: "Daily morning briefing",
    description: "Delivered at your local start of day",
  },
  {
    key: "timerAlerts",
    title: "Focus timer alerts",
    description: "Gentle notice when a focus session ends",
  },
  {
    key: "quietHours",
    title: "Quiet hours",
    description: "Mute non-urgent nudges after 6:30 PM",
  },
]

const themeOptions: { key: ThemeName; label: string; note: string }[] = [
  { key: "blue", label: "Luminous Blue", note: "Active" },
  { key: "ice", label: "Frosted Ice", note: "Light" },
  { key: "slate", label: "Calm Slate", note: "Neutral" },
]

function initials(name?: string | null): string {
  return (
    name
      ?.trim()
      .split(/\s+/)
      .slice(0, 2)
      .map((part) => part.charAt(0))
      .join("")
      .toUpperCase() || "G"
  )
}

export const Route = createFileRoute("/_layout/settings")({
  component: UserSettings,
  head: () => ({ meta: [{ title: "Settings - Cadence" }] }),
})

function UserSettings() {
  const { user } = useAuth()
  const profileQuery = useProfile()
  const updateProfile = useUpdateProfile()
  const { theme, setTheme } = useTheme()
  const queryClient = useQueryClient()
  const fileInput = useRef<HTMLInputElement>(null)
  const [name, setName] = useState(user?.full_name ?? "")
  const [feedback, setFeedback] = useState("")
  const preferences = profileQuery.data?.notification_preferences

  useEffect(() => {
    setName(user?.full_name ?? "")
  }, [user?.full_name])

  useEffect(() => {
    if (profileQuery.data) setTheme(profileQuery.data.theme)
  }, [profileQuery.data?.theme, setTheme, profileQuery.data])

  const updateName = useMutation({
    mutationFn: (body: UserUpdateMe) => UsersService.updateUserMe({ body }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["currentUser"] })
      setFeedback("Profile saved.")
    },
    onError: (error) => {
      setFeedback(
        error instanceof Error ? error.message : "Could not save your profile.",
      )
    },
  })

  const saveProfile = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setFeedback("")
    updateName.mutate({ full_name: name.trim() || null })
  }

  const exportData = async () => {
    setFeedback("")
    try {
      const response = await client.get({
        url: "/api/v1/profile/export",
      })
      if (response.error || !response.data) {
        throw new Error("Could not export your data.")
      }
      const file = new Blob([JSON.stringify(response.data, null, 2)], {
        type: "application/json",
      })
      const url = URL.createObjectURL(file)
      const link = document.createElement("a")
      link.href = url
      link.download = `cadence-backup-${new Date().toISOString().slice(0, 10)}.json`
      link.click()
      URL.revokeObjectURL(url)
      setFeedback("Backup downloaded.")
    } catch (error) {
      setFeedback(
        error instanceof Error ? error.message : "Could not export your data.",
      )
    }
  }

  const importData = async (file: File) => {
    setFeedback("")
    try {
      const backup: unknown = JSON.parse(await file.text())
      await client.post({
        url: "/api/v1/backup/import",
        body: { backup, mode: "merge" },
        headers: { "Content-Type": "application/json" },
      })
      await queryClient.invalidateQueries()
      setFeedback("Backup merged into your workspace.")
    } catch (error) {
      setFeedback(
        error instanceof Error
          ? error.message
          : "Could not import that backup.",
      )
    } finally {
      if (fileInput.current) fileInput.current.value = ""
    }
  }

  const resetData = async () => {
    if (
      !window.confirm(
        "Reset all tasks, projects, focus sessions, summaries, and profile data? This cannot be undone. Export a backup first if you may need it.",
      )
    ) {
      return
    }
    setFeedback("")
    try {
      await client.post({
        url: "/api/v1/backup/reset",
        body: { confirm: true },
        headers: { "Content-Type": "application/json" },
      })
      await queryClient.invalidateQueries()
      setFeedback("Your data has been reset.")
    } catch (error) {
      setFeedback(
        error instanceof Error ? error.message : "Could not reset your data.",
      )
    }
  }

  const onBackupChange = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    if (file) void importData(file)
  }

  const saveTheme = async (nextTheme: ThemeName) => {
    const previousTheme = profileQuery.data?.theme ?? theme
    setFeedback("")
    setTheme(nextTheme)
    try {
      await updateProfile.mutateAsync({ theme: nextTheme })
      toast.success("Theme preference saved.")
    } catch (error) {
      setTheme(previousTheme)
      setFeedback(
        error instanceof Error
          ? error.message
          : "Could not save theme preference.",
      )
    }
  }

  const savePreference = async (key: PreferenceKey) => {
    if (!preferences) return
    const preferenceUpdate: NotificationPreferencesUpdate = {
      [key]: !preferences[key],
    }
    setFeedback("")
    try {
      await updateProfile.mutateAsync({
        notification_preferences: preferenceUpdate,
      })
      toast.success("Notification preference saved.")
    } catch (error) {
      setFeedback(
        error instanceof Error
          ? error.message
          : "Could not save notification preference.",
      )
    }
  }

  const displayName = user?.full_name?.trim() || "Guest workspace"

  return (
    <div className="flex flex-col gap-2xl">
      <header className="flex flex-col gap-lg">
        <div className="flex flex-col gap-xs">
          <h1 className="font-display text-display-lg text-on-surface text-balance">
            Workspace <span className="text-primary">settings.</span>
          </h1>
          <p className="font-body text-body-lg text-on-surface-variant">
            Manage your profile, notification cadence, integrations, and visual
            theme.
          </p>
        </div>
      </header>

      <section className="grid grid-cols-1 items-start gap-xl lg:grid-cols-12">
        <div className="flex flex-col gap-xl lg:col-span-6">
          <article className="flex flex-col gap-lg rounded-xl border border-outline-variant bg-surface-container-lowest p-2xl shadow-sm">
            <header className="flex items-center justify-between gap-md">
              <h2 className="font-title text-title-lg text-on-surface">
                Profile details
              </h2>
              <span className="rounded-full bg-primary-container px-md py-xs font-label text-label-sm text-on-primary-container">
                Guest session
              </span>
            </header>

            <div className="flex items-center gap-lg">
              <span
                role="img"
                aria-label={displayName}
                className="inline-flex h-16 w-16 shrink-0 items-center justify-center rounded-full border border-outline-variant bg-primary-container font-title text-title-lg text-primary shadow-sm"
              >
                {initials(user?.full_name)}
              </span>
              <div className="flex flex-col gap-xs">
                <span className="font-headline text-headline-md text-on-surface">
                  {displayName}
                </span>
                <span className="font-body text-body-sm text-on-surface-variant">
                  {profileQuery.data?.role || "Personal guest workspace"}
                </span>
              </div>
            </div>

            <form onSubmit={saveProfile} className="flex flex-col gap-md">
              <div className="grid grid-cols-1 gap-md sm:grid-cols-2">
                <label className="flex flex-col gap-xs">
                  <span className="font-label text-label-sm text-on-surface-variant">
                    Display name
                  </span>
                  <input
                    type="text"
                    maxLength={30}
                    value={name}
                    onChange={(event) => setName(event.target.value)}
                    className="rounded-md border border-outline-variant bg-surface-container-low px-md py-sm font-body text-body-md text-on-surface focus:border-violet-accent focus:outline-none focus:ring-0"
                  />
                </label>
                <label className="flex flex-col gap-xs">
                  <span className="font-label text-label-sm text-on-surface-variant">
                    Work email
                  </span>
                  <input
                    type="email"
                    value={user?.email ?? ""}
                    readOnly
                    className="rounded-md border border-outline-variant bg-surface-container-low px-md py-sm font-body text-body-md text-on-surface focus:outline-none focus:ring-0"
                  />
                </label>
              </div>
              <div className="flex justify-end">
                <button
                  type="submit"
                  disabled={updateName.isPending}
                  className="rounded-full bg-primary px-xl py-sm font-label text-label-lg text-on-primary transition-colors hover:bg-violet-accent disabled:opacity-60"
                >
                  {updateName.isPending ? "Saving…" : "Save profile"}
                </button>
              </div>
            </form>

            <div className="flex flex-col gap-md border-t border-outline-variant pt-lg">
              <h3 className="font-title text-title-sm text-on-surface">
                Guest data
              </h3>
              <p className="font-body text-body-sm text-on-surface-variant">
                Clearing browser data can remove access to this guest workspace.
                Keep a backup.
              </p>
              <div className="flex flex-wrap gap-sm">
                <button
                  type="button"
                  onClick={() => void exportData()}
                  className="rounded-full border border-outline-variant bg-surface-container-low px-lg py-sm font-label text-label-md text-on-surface hover:bg-primary-container"
                >
                  Export my data
                </button>
                <button
                  type="button"
                  onClick={() => fileInput.current?.click()}
                  className="rounded-full border border-outline-variant bg-surface-container-low px-lg py-sm font-label text-label-md text-on-surface hover:bg-primary-container"
                >
                  Import backup
                </button>
                <input
                  ref={fileInput}
                  type="file"
                  accept="application/json,.json"
                  className="sr-only"
                  aria-label="Choose a Cadence backup file"
                  onChange={onBackupChange}
                />
                <button
                  type="button"
                  onClick={() => void resetData()}
                  className="rounded-full border border-outline-variant bg-surface-container-low px-lg py-sm font-label text-label-md text-priority-high hover:bg-primary-container"
                >
                  Reset my data
                </button>
              </div>
              <p
                className="font-body text-body-sm text-on-surface-variant"
                role="status"
                aria-live="polite"
              >
                {feedback}
              </p>
            </div>
          </article>

          <article className="flex flex-col gap-lg rounded-xl border border-outline-variant bg-surface-container-lowest p-2xl shadow-sm">
            <h2 className="font-title text-title-lg text-on-surface">
              Application theme
            </h2>
            {profileQuery.isLoading && (
              <p
                className="font-body text-body-sm text-on-surface-variant"
                role="status"
              >
                Loading saved preferences…
              </p>
            )}
            {profileQuery.isError && (
              <p
                className="font-body text-body-sm text-priority-high"
                role="alert"
              >
                Could not load saved preferences. Theme changes are unavailable.
              </p>
            )}
            <div className="grid grid-cols-1 gap-md sm:grid-cols-3">
              {themeOptions.map((item) => {
                const active = theme === item.key
                return (
                  <button
                    key={item.key}
                    type="button"
                    aria-pressed={active}
                    disabled={
                      profileQuery.isLoading ||
                      profileQuery.isError ||
                      updateProfile.isPending
                    }
                    onClick={() => void saveTheme(item.key)}
                    className={`flex flex-col items-start gap-sm rounded-lg p-md text-left ${
                      active
                        ? "border-2 border-violet-accent bg-primary-container"
                        : "border border-outline-variant bg-surface-container-low hover:border-violet-accent"
                    }`}
                  >
                    <span className="flex items-center gap-xs">
                      <span className="h-4 w-4 rounded-full bg-primary" />
                      <span className="h-4 w-4 rounded-full bg-violet-accent" />
                    </span>
                    <span
                      className={`font-title text-title-sm ${
                        active ? "text-on-primary-container" : "text-on-surface"
                      }`}
                    >
                      {item.label}
                    </span>
                    <span
                      className={`font-body text-body-sm ${
                        active ? "text-primary" : "text-on-surface-variant"
                      }`}
                    >
                      {active ? "Active" : item.note}
                    </span>
                  </button>
                )
              })}
            </div>
          </article>
        </div>

        <div className="flex flex-col gap-xl lg:col-span-6">
          <article className="flex flex-col gap-md rounded-xl border border-outline-variant bg-surface-container-lowest p-2xl shadow-sm">
            <h2 className="font-title text-title-lg text-on-surface">
              Notification preferences
            </h2>
            {profileQuery.isLoading && (
              <p
                className="font-body text-body-sm text-on-surface-variant"
                role="status"
              >
                Loading saved preferences…
              </p>
            )}
            {profileQuery.isError && (
              <p
                className="font-body text-body-sm text-priority-high"
                role="alert"
              >
                Could not load saved preferences. Notifications are unavailable.
              </p>
            )}
            <ul className="flex flex-col gap-sm">
              {notificationOptions.map((option) => {
                const active = preferences?.[option.key] ?? false
                return (
                  <li
                    key={option.key}
                    className="flex items-center justify-between gap-md rounded-md bg-surface-container-low p-md"
                  >
                    <div className="flex flex-col">
                      <span className="font-title text-title-sm text-on-surface">
                        {option.title}
                      </span>
                      <span className="font-body text-body-sm text-on-surface-variant">
                        {option.description}
                      </span>
                    </div>
                    <button
                      type="button"
                      aria-label={`${active ? "Disable" : "Enable"} ${option.title}`}
                      aria-pressed={active}
                      disabled={!preferences || updateProfile.isPending}
                      onClick={() => void savePreference(option.key)}
                      className={`flex h-7 w-12 items-center rounded-full p-xs transition-colors ${
                        active
                          ? "justify-end bg-primary"
                          : "justify-start bg-surface-container-highest"
                      }`}
                    >
                      <span
                        className={`h-5 w-5 rounded-full shadow-sm ${
                          active
                            ? "bg-on-primary"
                            : "bg-surface-container-lowest"
                        }`}
                      />
                    </button>
                  </li>
                )
              })}
            </ul>
          </article>

          <article className="flex flex-col gap-md rounded-xl border border-outline-variant bg-surface-container-lowest p-2xl shadow-sm">
            <h2 className="font-title text-title-lg text-on-surface">
              System integrations
            </h2>
            <ul className="flex flex-col gap-sm">
              {[
                {
                  name: "Google Calendar",
                  description: "Two-way event and buffer sync",
                  configurable: false,
                },
                {
                  name: "Slack",
                  description: "Auto DND status during focus",
                  configurable: false,
                },
                {
                  name: "Linear",
                  description: "Import assigned sprint issues",
                  configurable: true,
                },
              ].map((integration) => (
                <li
                  key={integration.name}
                  className="flex items-center justify-between gap-md rounded-md bg-surface-container-low p-md"
                >
                  <div className="flex flex-col">
                    <span className="font-title text-title-sm text-on-surface">
                      {integration.name}
                    </span>
                    <span className="font-body text-body-sm text-on-surface-variant">
                      {integration.description}
                    </span>
                  </div>
                  {integration.configurable ? (
                    <button
                      type="button"
                      onClick={() =>
                        toast.info("Linear integration is not configured.")
                      }
                      className="rounded-full bg-primary-container px-md py-xs font-label text-label-sm text-on-primary-container hover:bg-violet-soft"
                    >
                      Configure
                    </button>
                  ) : (
                    <span className="rounded-full bg-surface-container-low px-md py-xs font-label text-label-sm text-on-surface-variant">
                      Not connected
                    </span>
                  )}
                </li>
              ))}
            </ul>
          </article>
        </div>
      </section>
    </div>
  )
}

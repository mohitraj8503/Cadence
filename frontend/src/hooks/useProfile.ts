import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { toast } from "sonner"

import { client } from "@/client/client.gen"
import { isLoggedIn } from "@/hooks/useAuth"

export type EnergyPeak = "morning" | "afternoon" | "evening"
export type CoachingTone = "calm" | "direct" | "encouraging"
export type ThemeName = "blue" | "ice" | "slate"

export interface NotificationPreferences {
  morningBriefing: boolean
  timerAlerts: boolean
  quietHours: boolean
}

export type NotificationPreferencesUpdate = Partial<NotificationPreferences>

export interface UserProfile {
  id: string
  user_id: string
  role: string | null
  about_text: string | null
  goals: string[]
  work_days: number[]
  work_start: string
  work_end: string
  daily_capacity_minutes: number
  energy_peak: EnergyPeak
  session_minutes: number
  coaching_tone: CoachingTone
  focus_categories: string[]
  theme: ThemeName
  notification_preferences: NotificationPreferences
  onboarding_completed: boolean
  created_at?: string | null
  updated_at?: string | null
}

export interface ProfileUpdateInput {
  role?: string | null
  about_text?: string | null
  goals?: string[]
  work_days?: number[]
  work_start?: string
  work_end?: string
  daily_capacity_minutes?: number
  energy_peak?: EnergyPeak
  session_minutes?: number
  coaching_tone?: CoachingTone
  focus_categories?: string[]
  theme?: ThemeName
  notification_preferences?: NotificationPreferencesUpdate
  onboarding_completed?: boolean
}

export interface StarterTaskPreview {
  title: string
  estimated_minutes: number
  priority: "low" | "medium" | "high" | "urgent"
  category: string
}

export interface ProfileExtractResult {
  name: string | null
  role: string
  about_text: string
  goals: string[]
  focus_categories: string[]
  work_days: number[]
  work_start: string
  work_end: string
  daily_capacity_minutes: number
  energy_peak: EnergyPeak
  session_minutes: number
  coaching_tone: CoachingTone
  starter_tasks: StarterTaskPreview[]
  source: "ai" | "rules"
}

export const ONBOARDING_DRAFT_KEY = "cadence_onboarding_draft"

export function saveOnboardingDraft(draft: ProfileExtractResult) {
  try {
    sessionStorage.setItem(ONBOARDING_DRAFT_KEY, JSON.stringify(draft))
  } catch {
    // ignore storage quota errors
  }
}

export function loadOnboardingDraft(): ProfileExtractResult | null {
  try {
    const raw = sessionStorage.getItem(ONBOARDING_DRAFT_KEY)
    if (!raw) return null
    return JSON.parse(raw) as ProfileExtractResult
  } catch {
    return null
  }
}

export function clearOnboardingDraft() {
  try {
    sessionStorage.removeItem(ONBOARDING_DRAFT_KEY)
  } catch {
    // ignore
  }
}

export function useProfile() {
  return useQuery({
    queryKey: ["profile"],
    enabled: isLoggedIn(),
    queryFn: async (): Promise<UserProfile> => {
      const resp = await client.get({
        url: "/api/v1/profile",
      })
      if (resp.error || !resp.data) {
        throw new Error("Failed to load profile")
      }
      return resp.data as unknown as UserProfile
    },
  })
}

export function useUpdateProfile() {
  const queryClient = useQueryClient()
  return useMutation({
    scope: { id: "profile-updates" },
    mutationFn: async (data: ProfileUpdateInput): Promise<UserProfile> => {
      const resp = await client.put({
        url: "/api/v1/profile",
        body: data,
        headers: { "Content-Type": "application/json" },
      })
      if (resp.error || !resp.data) {
        throw new Error("Failed to update profile")
      }
      return resp.data as unknown as UserProfile
    },
    onSuccess: async (profile) => {
      queryClient.setQueryData(["profile"], profile)
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["profile"] }),
        queryClient.invalidateQueries({ queryKey: ["currentUser"] }),
        queryClient.invalidateQueries({ queryKey: ["planner-today"] }),
      ])
    },
    onError: () => {
      toast.error("Could not save profile changes")
    },
  })
}

export function useExtractProfilePreview(isPublic: boolean) {
  return useMutation({
    mutationFn: async (input: {
      name?: string
      role?: string
      text: string
    }): Promise<ProfileExtractResult> => {
      const url = isPublic
        ? "/api/v1/profile/extract-preview"
        : "/api/v1/profile/extract"
      const resp = await client.post({
        url,
        body: input,
        headers: { "Content-Type": "application/json" },
      })
      if (resp.error || !resp.data) {
        const status =
          "response" in resp && resp.response
            ? (resp.response as { status?: number }).status
            : undefined
        if (status === 429) {
          throw new Error("Preview limit reached (5/hr). Sign up to continue!")
        }
        throw new Error("Could not extract profile details")
      }
      return resp.data as unknown as ProfileExtractResult
    },
  })
}

export async function exportProfileJson(): Promise<Record<string, unknown>> {
  const resp = await client.get({
    url: "/api/v1/profile/export",
  })
  if (resp.error || !resp.data) {
    throw new Error("Failed to export data")
  }
  return resp.data as unknown as Record<string, unknown>
}

export function useDeleteProfile() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async () => {
      const resp = await client.delete({
        url: "/api/v1/profile",
      })
      if (resp.error) {
        throw new Error("Failed to reset profile")
      }
      return resp.data
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["profile"] })
      queryClient.invalidateQueries({ queryKey: ["currentUser"] })
      toast.success("Profile reset")
    },
  })
}

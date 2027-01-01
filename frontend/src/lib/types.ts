export type User = {
  id: number
  email: string
  is_active: boolean
  created_at: string | null
}

export type Profile = {
  full_name: string | null
  skills: string[]
  experience_years: number | null
  preferred_roles: string[]
  expected_salary: number | null
  current_salary: number | null
  location: string | null
  notice_period_days: number | null
  work_mode: string | null
  employment_type: string | null
  updated_at: string | null
}

export type Resume = {
  id: number
  filename: string
  extracted_data: {
    skills?: string[]
    experience_years?: number | null
    [key: string]: unknown
  }
  updated_at: string | null
}

export type Job = {
  id: number
  title: string | null
  company: string | null
  location: string | null
  site: string | null
  job_url: string | null
  job_url_direct: string | null
  job_type: string | null
  is_remote: boolean | null
  date_posted: string | null
  min_amount: number | null
  max_amount: number | null
  currency: string | null
  interval: string | null
  salary_source: string | null
  description?: string | null
  search_term: string | null
  search_location: string | null
  first_seen_at: string | null
  last_seen_at: string | null
  times_seen: number | null
  match_score: number | null
  matching_skills: string[]
  missing_skills: string[]
  reason: string | null
  shortlisted: boolean
  ignored: boolean
  experience: string | null
  job_skills: string | null
  job_level: string | null
  job_function: string | null
  work_from_home_type: string | null
  listing_type: string | null
  vacancy_count: string | null
  company_industry: string | null
  company_num_employees: string | null
  company_rating: string | null
  company_revenue: string | null
  company_reviews_count: string | null
  company_url: string | null
  company_url_direct: string | null
  company_addresses: string | null
  company_description: string | null
  company_logo: string | null
  emails: string | null
}

export type Application = {
  id: number
  job_id: number | null
  title: string
  company: string | null
  job_url: string | null
  status: string
  notes: string | null
  follow_up_date: string | null
  source: string | null
  applied_at: string | null
  archived: boolean
  created_at: string | null
  updated_at: string | null
}

export type AuthResponse = {
  token: string
  user: User
  profile: Profile
}

export type MeResponse = {
  user: User
  profile: Profile
  resume: Resume | null
}

export type Dashboard = {
  jobs_discovered: number
  highly_matched_jobs: number
  shortlisted_jobs: number
  applications_total: number
  status_breakdown: Record<string, number>
  pending_follow_ups: Application[]
  recommended_jobs: Job[]
  recent_activity: Application[]
  next_actions: string[]
}

export const APPLICATION_STATUSES = [
  "shortlisted",
  "ready_to_apply",
  "applied",
  "recruiter_responded",
  "hr_screening",
  "technical_interview",
  "final_interview",
  "offer_received",
  "offer_accepted",
  "joined",
  "rejected",
  "on_hold",
  "withdrawn",
  "no_response",
  "offer_declined",
] as const

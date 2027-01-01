import { Fragment, useMemo, useState, type FormEvent } from "react"
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Link, useNavigate } from "react-router-dom"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { Select } from "@/components/ui/select"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { api } from "@/lib/api"
import { displayValue, formatDate, formatJobType, formatSalary } from "@/lib/job-format"
import type { Job } from "@/lib/types"

type JobsResponse = {
  total: number
  count: number
  jobs: Job[]
}

type JobFiltersResponse = {
  titles: string[]
  companies: string[]
  locations: string[]
  sites: string[]
  job_types: string[]
  experiences: string[]
  work_modes: string[]
  industries: string[]
}

type JobFilterState = {
  title: string
  company: string
  location: string
  site: string
  job_type: string
  experience: string
  work_mode: string
  industry: string
}

const EMPTY_FILTERS: JobFilterState = {
  title: "",
  company: "",
  location: "",
  site: "",
  job_type: "",
  experience: "",
  work_mode: "",
  industry: "",
}

const PAGE_SIZE = 50
const TABLE_COLUMNS = 23

function jobSkills(job: Job) {
  if (job.matching_skills.length > 0) return job.matching_skills
  return (job.job_skills || "")
    .split(",")
    .map((skill) => skill.trim())
    .filter(Boolean)
}

export function JobsPage() {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const [filters, setFilters] = useState<JobFilterState>(EMPTY_FILTERS)
  const [draft, setDraft] = useState<JobFilterState>(EMPTY_FILTERS)
  const [offset, setOffset] = useState(0)
  const [expandedId, setExpandedId] = useState<number | null>(null)

  const filterParams = useMemo(() => {
    const params = new URLSearchParams()
    Object.entries(draft).forEach(([key, value]) => {
      if (value) params.set(key, value)
    })
    return params.toString()
  }, [draft])

  const optionsQuery = useQuery({
    queryKey: ["job-filters", filterParams],
    queryFn: () => api<JobFiltersResponse>(`/api/v1/me/jobs/filters${filterParams ? `?${filterParams}` : ""}`),
    placeholderData: keepPreviousData,
  })

  const jobsQuery = useQuery({
    queryKey: ["jobs", filters, offset],
    queryFn: () => {
      const params = new URLSearchParams({
        sort: "match_score",
        limit: String(PAGE_SIZE),
        offset: String(offset),
      })
      Object.entries(filters).forEach(([key, value]) => {
        if (value) params.set(key, value)
      })
      return api<JobsResponse>(`/api/v1/me/jobs?${params.toString()}`)
    },
  })

  const refresh = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["jobs"] }),
      queryClient.invalidateQueries({ queryKey: ["dashboard"] }),
      queryClient.invalidateQueries({ queryKey: ["applications"] }),
    ])
  }

  const actionMutation = useMutation({
    mutationFn: ({ jobId, payload }: { jobId: number; payload: { shortlisted?: boolean; ignored?: boolean } }) =>
      api(`/api/v1/me/jobs/${jobId}/actions`, {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: refresh,
  })

  const trackMutation = useMutation({
    mutationFn: (job: Job) =>
      api("/api/v1/me/applications", {
        method: "POST",
        body: JSON.stringify({ job_id: job.id, status: "shortlisted" }),
      }),
    onSuccess: async () => {
      await refresh()
      navigate("/applications")
    },
  })

  function onFilter(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setOffset(0)
    setExpandedId(null)
    setFilters(draft)
  }

  function updateDraft(field: keyof JobFilterState, value: string) {
    setDraft((current) => ({ ...current, [field]: value }))
  }

  const jobs = jobsQuery.data?.jobs || []
  const total = jobsQuery.data?.total || 0
  const busy = actionMutation.isPending || trackMutation.isPending

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Jobs</h1>
        <p className="text-sm text-muted-foreground">
          Stored jobs with company, experience, salary, skills, and match details.
        </p>
      </div>
      <Card>
        <CardContent>
          <form className="grid gap-3 md:grid-cols-2 xl:grid-cols-4" onSubmit={onFilter}>
            <FilterSelect
              label="Title"
              value={draft.title}
              options={optionsQuery.data?.titles || []}
              onChange={(value) => updateDraft("title", value)}
            />
            <FilterSelect
              label="Company"
              value={draft.company}
              options={optionsQuery.data?.companies || []}
              onChange={(value) => updateDraft("company", value)}
            />
            <FilterSelect
              label="Location"
              value={draft.location}
              options={optionsQuery.data?.locations || []}
              onChange={(value) => updateDraft("location", value)}
            />
            <FilterSelect
              label="Site"
              value={draft.site}
              options={optionsQuery.data?.sites || []}
              onChange={(value) => updateDraft("site", value)}
            />
            <FilterSelect
              label="Job type"
              value={draft.job_type}
              options={optionsQuery.data?.job_types || []}
              formatOption={formatJobType}
              onChange={(value) => updateDraft("job_type", value)}
            />
            <FilterSelect
              label="Experience"
              value={draft.experience}
              options={optionsQuery.data?.experiences || []}
              onChange={(value) => updateDraft("experience", value)}
            />
            <FilterSelect
              label="Work mode"
              value={draft.work_mode}
              options={optionsQuery.data?.work_modes || []}
              onChange={(value) => updateDraft("work_mode", value)}
            />
            <FilterSelect
              label="Industry"
              value={draft.industry}
              options={optionsQuery.data?.industries || []}
              onChange={(value) => updateDraft("industry", value)}
            />
            <div className="flex items-end gap-2">
              <Button type="submit" variant="outline">
                Filter
              </Button>
              <Button
                type="button"
                variant="outline"
                onClick={() => {
                  setDraft(EMPTY_FILTERS)
                  setFilters(EMPTY_FILTERS)
                  setOffset(0)
                  setExpandedId(null)
                }}
              >
                Clear
              </Button>
            </div>
          </form>
          {optionsQuery.isError ? <p className="mt-3 text-sm text-destructive">{optionsQuery.error.message}</p> : null}
        </CardContent>
      </Card>
      {jobsQuery.isLoading ? <p className="text-sm text-muted-foreground">Loading jobs...</p> : null}
      {jobsQuery.isError ? <p className="text-sm text-destructive">{jobsQuery.error.message}</p> : null}
      {jobs.length === 0 && !jobsQuery.isLoading ? (
        <p className="text-sm text-muted-foreground">No jobs in the database yet.</p>
      ) : (
        <div className="space-y-2">
          <p className="text-xs text-muted-foreground">Scroll sideways to see experience, company details, skills, and actions.</p>
          <div className="rounded-xl border">
          <Table className="min-w-[2200px]">
            <TableHeader>
              <TableRow>
                <TableHead className="sticky left-0 z-20 min-w-16 bg-background">Match</TableHead>
                <TableHead className="sticky left-16 z-20 bg-background">Title</TableHead>
                <TableHead>Company</TableHead>
                <TableHead>Location</TableHead>
                <TableHead>Experience</TableHead>
                <TableHead>Job type</TableHead>
                <TableHead>Work mode</TableHead>
                <TableHead>Remote</TableHead>
                <TableHead>Salary</TableHead>
                <TableHead>Industry</TableHead>
                <TableHead>Employees</TableHead>
                <TableHead>Rating</TableHead>
                <TableHead>Reviews</TableHead>
                <TableHead>Revenue</TableHead>
                <TableHead>Address</TableHead>
                <TableHead>Skills</TableHead>
                <TableHead>Vacancies</TableHead>
                <TableHead>Listing</TableHead>
                <TableHead>Emails</TableHead>
                <TableHead>Posted</TableHead>
                <TableHead>Site</TableHead>
                <TableHead>Status</TableHead>
                <TableHead>Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {jobs.map((job) => (
                <Fragment key={job.id}>
                  <TableRow>
                    <TableCell className="sticky left-0 z-10 min-w-16 bg-background font-semibold">{displayValue(job.match_score)}</TableCell>
                    <TableCell className="sticky left-16 z-10 min-w-56 bg-background">
                      <Link to={`/jobs/${job.id}`} className="font-medium hover:underline">
                        {job.title || "Untitled"}
                      </Link>
                      <button
                        type="button"
                        className="mt-1 block text-xs text-muted-foreground hover:underline"
                        onClick={() => setExpandedId(expandedId === job.id ? null : job.id)}
                      >
                        {expandedId === job.id ? "Hide details" : "Show details"}
                      </button>
                    </TableCell>
                    <TableCell className="min-w-44">
                      <div className="flex items-start gap-2">
                        {job.company_logo ? (
                          <img
                            src={job.company_logo}
                            alt=""
                            className="mt-0.5 size-7 rounded border object-contain"
                          />
                        ) : null}
                        <div>
                          <div>{displayValue(job.company)}</div>
                          {job.company_url_direct || job.company_url ? (
                            <a
                              href={job.company_url_direct || job.company_url || undefined}
                              target="_blank"
                              rel="noreferrer"
                              className="text-xs text-muted-foreground hover:underline"
                            >
                              Company page
                            </a>
                          ) : null}
                        </div>
                      </div>
                    </TableCell>
                    <TableCell className="min-w-36">{displayValue(job.location)}</TableCell>
                    <TableCell className="whitespace-nowrap">{displayValue(job.experience)}</TableCell>
                    <TableCell className="whitespace-nowrap">{formatJobType(job.job_type)}</TableCell>
                    <TableCell className="min-w-32">
                      {displayValue(job.work_from_home_type || (job.is_remote ? "Remote" : null))}
                    </TableCell>
                    <TableCell>{displayValue(job.is_remote)}</TableCell>
                    <TableCell className="min-w-40 whitespace-nowrap">{formatSalary(job)}</TableCell>
                    <TableCell className="min-w-36">{displayValue(job.company_industry)}</TableCell>
                    <TableCell className="min-w-36">{displayValue(job.company_num_employees)}</TableCell>
                    <TableCell>{displayValue(job.company_rating)}</TableCell>
                    <TableCell>{displayValue(job.company_reviews_count)}</TableCell>
                    <TableCell className="min-w-36">{displayValue(job.company_revenue)}</TableCell>
                    <TableCell className="min-w-40">{displayValue(job.company_addresses)}</TableCell>
                    <TableCell className="min-w-48">
                      <div className="flex flex-wrap gap-1">
                        {jobSkills(job)
                          .slice(0, 6)
                          .map((skill) => (
                            <Badge key={skill} variant="outline">
                              {skill}
                            </Badge>
                          ))}
                        {jobSkills(job).length === 0 ? "—" : null}
                      </div>
                    </TableCell>
                    <TableCell>{displayValue(job.vacancy_count)}</TableCell>
                    <TableCell>{displayValue(job.listing_type)}</TableCell>
                    <TableCell className="min-w-36">{displayValue(job.emails)}</TableCell>
                    <TableCell className="whitespace-nowrap">{formatDate(job.date_posted)}</TableCell>
                    <TableCell className="capitalize">{displayValue(job.site)}</TableCell>
                    <TableCell>
                      {job.shortlisted ? <Badge>Shortlisted</Badge> : <span className="text-muted-foreground">Open</span>}
                    </TableCell>
                    <TableCell className="min-w-64">
                      <div className="flex flex-wrap gap-1.5">
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          disabled={busy}
                          onClick={() =>
                            actionMutation.mutate({ jobId: job.id, payload: { shortlisted: !job.shortlisted } })
                          }
                        >
                          {job.shortlisted ? "Unshortlist" : "Shortlist"}
                        </Button>
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          disabled={busy}
                          onClick={() => actionMutation.mutate({ jobId: job.id, payload: { ignored: true } })}
                        >
                          Ignore
                        </Button>
                        <Button type="button" size="sm" disabled={busy} onClick={() => trackMutation.mutate(job)}>
                          Track
                        </Button>
                        {job.job_url ? (
                          <Button type="button" variant="outline" size="sm" asChild>
                            <a href={job.job_url} target="_blank" rel="noreferrer">
                              Open
                            </a>
                          </Button>
                        ) : null}
                      </div>
                    </TableCell>
                  </TableRow>
                  {expandedId === job.id ? (
                    <TableRow>
                      <TableCell colSpan={TABLE_COLUMNS} className="bg-muted/30">
                        <JobDetailGrid job={job} />
                      </TableCell>
                    </TableRow>
                  ) : null}
                </Fragment>
              ))}
            </TableBody>
          </Table>
          </div>
        </div>
      )}
      <div className="flex items-center justify-between gap-3">
        <p className="text-sm text-muted-foreground">
          Showing {jobs.length} of {total} jobs
        </p>
        <div className="flex gap-2">
          <Button
            type="button"
            variant="outline"
            disabled={offset === 0}
            onClick={() => {
              setExpandedId(null)
              setOffset(Math.max(0, offset - PAGE_SIZE))
            }}
          >
            Previous
          </Button>
          <Button
            type="button"
            variant="outline"
            disabled={offset + PAGE_SIZE >= total}
            onClick={() => {
              setExpandedId(null)
              setOffset(offset + PAGE_SIZE)
            }}
          >
            Next
          </Button>
        </div>
      </div>
    </div>
  )
}

export function JobDetailGrid({ job }: { job: Job }) {
  return (
    <div className="space-y-3">
      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        <Detail label="Experience" value={job.experience} />
        <Detail label="Job type" value={formatJobType(job.job_type)} />
        <Detail label="Job level" value={job.job_level} />
        <Detail label="Job function" value={job.job_function} />
        <Detail label="Work mode" value={job.work_from_home_type} />
        <Detail label="Remote" value={job.is_remote} />
        <Detail label="Salary" value={formatSalary(job)} />
        <Detail label="Salary source" value={job.salary_source} />
        <Detail label="Listing type" value={job.listing_type} />
        <Detail label="Vacancies" value={job.vacancy_count} />
        <Detail label="Industry" value={job.company_industry} />
        <Detail label="Employees" value={job.company_num_employees} />
        <Detail label="Rating" value={job.company_rating} />
        <Detail label="Reviews" value={job.company_reviews_count} />
        <Detail label="Revenue" value={job.company_revenue} />
        <Detail label="Company address" value={job.company_addresses} />
        <Detail label="Emails" value={job.emails} />
        <Detail label="Posted" value={formatDate(job.date_posted)} />
        <Detail label="Search term" value={job.search_term} />
        <Detail label="Search location" value={job.search_location} />
        <Detail label="First seen" value={formatDate(job.first_seen_at)} />
        <Detail label="Last seen" value={formatDate(job.last_seen_at)} />
        <Detail label="Times seen" value={job.times_seen} />
        <Detail label="Matching skills" value={job.matching_skills.join(", ")} />
        <Detail label="Missing skills" value={job.missing_skills.join(", ")} />
        <Detail label="Job skills" value={job.job_skills} />
        <Detail label="Match reason" value={job.reason} />
        <Detail label="Job URL" value={job.job_url} />
        <Detail label="Direct job URL" value={job.job_url_direct} />
        <Detail label="Company URL" value={job.company_url_direct || job.company_url} />
      </div>
      {job.company_description ? (
        <div>
          <p className="text-xs text-muted-foreground">Company description</p>
          <p className="text-sm text-muted-foreground">{job.company_description}</p>
        </div>
      ) : null}
      {job.description ? (
        <pre className="whitespace-pre-wrap font-sans text-sm leading-6">{job.description}</pre>
      ) : (
        <p className="text-sm text-muted-foreground">No job description stored for this posting.</p>
      )}
    </div>
  )
}

function FilterSelect({
  label,
  value,
  options,
  onChange,
  formatOption,
}: {
  label: string
  value: string
  options: string[]
  onChange: (value: string) => void
  formatOption?: (value: string) => string
}) {
  return (
    <label className="space-y-1">
      <span className="text-xs text-muted-foreground">{label}</span>
      <Select value={value} onChange={(event) => onChange(event.target.value)}>
        <option value="">All {label.toLowerCase()}</option>
        {options.map((option) => (
          <option key={option} value={option}>
            {formatOption ? formatOption(option) : option}
          </option>
        ))}
      </Select>
    </label>
  )
}

function Detail({ label, value }: { label: string; value: string | number | boolean | null | undefined }) {
  return (
    <div>
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className="text-sm">{displayValue(value)}</p>
    </div>
  )
}

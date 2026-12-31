import { useState, type FormEvent } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { useNavigate } from "react-router-dom"

import { JobCard } from "@/components/job-card"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { api } from "@/lib/api"
import type { Job } from "@/lib/types"

type JobsResponse = {
  total: number
  count: number
  jobs: Job[]
}

export function JobsPage() {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const [filters, setFilters] = useState({ q: "", location: "" })

  const jobsQuery = useQuery({
    queryKey: ["jobs", filters],
    queryFn: () => {
      const params = new URLSearchParams({ sort: "match_score", limit: "50" })
      if (filters.q) params.set("q", filters.q)
      if (filters.location) params.set("location", filters.location)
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
    const form = new FormData(event.currentTarget)
    setFilters({
      q: String(form.get("q") || ""),
      location: String(form.get("location") || ""),
    })
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Jobs</h1>
        <p className="text-sm text-muted-foreground">Review jobs already stored in the database.</p>
      </div>
      <Card>
        <CardContent>
          <form className="grid gap-3 md:grid-cols-[1fr_1fr_auto]" onSubmit={onFilter}>
            <Input name="q" placeholder="Filter title or company" defaultValue={filters.q} />
            <Input name="location" placeholder="Filter location" defaultValue={filters.location} />
            <Button type="submit" variant="outline">
              Filter
            </Button>
          </form>
        </CardContent>
      </Card>
      {jobsQuery.isLoading ? <p className="text-sm text-muted-foreground">Loading jobs...</p> : null}
      {jobsQuery.isError ? <p className="text-sm text-destructive">{jobsQuery.error.message}</p> : null}
      <div className="space-y-3">
        {(jobsQuery.data?.jobs || []).length === 0 && !jobsQuery.isLoading ? (
          <p className="text-sm text-muted-foreground">No jobs in the database yet.</p>
        ) : (
          (jobsQuery.data?.jobs || []).map((job) => (
            <JobCard
              key={job.id}
              job={job}
              busy={actionMutation.isPending || trackMutation.isPending}
              onShortlist={(item) =>
                actionMutation.mutate({ jobId: item.id, payload: { shortlisted: !item.shortlisted } })
              }
              onIgnore={(item) => actionMutation.mutate({ jobId: item.id, payload: { ignored: true } })}
              onTrack={(item) => trackMutation.mutate(item)}
            />
          ))
        )}
      </div>
    </div>
  )
}

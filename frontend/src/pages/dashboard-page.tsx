import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { useNavigate } from "react-router-dom"

import { JobCard } from "@/components/job-card"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { api } from "@/lib/api"
import type { Dashboard, Job } from "@/lib/types"

export function DashboardPage() {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const dashboardQuery = useQuery({
    queryKey: ["dashboard"],
    queryFn: () => api<Dashboard>("/api/v1/me/dashboard"),
  })

  const refresh = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["dashboard"] }),
      queryClient.invalidateQueries({ queryKey: ["jobs"] }),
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

  if (dashboardQuery.isLoading) {
    return <p className="text-sm text-muted-foreground">Loading dashboard...</p>
  }
  if (dashboardQuery.isError) {
    return <p className="text-sm text-destructive">{dashboardQuery.error.message}</p>
  }

  const dashboard = dashboardQuery.data
  if (!dashboard) return null

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Dashboard</h1>
        <p className="text-sm text-muted-foreground">Review matches, follow-ups, and next actions.</p>
      </div>
      <div className="grid gap-4 md:grid-cols-3">
        <StatCard label="Discovered jobs" value={dashboard.jobs_discovered} />
        <StatCard label="Highly matched" value={dashboard.highly_matched_jobs} />
        <StatCard label="Applications" value={dashboard.applications_total} />
      </div>
      <Card>
        <CardHeader>
          <CardTitle>Next actions</CardTitle>
        </CardHeader>
        <CardContent className="space-y-2">
          {dashboard.next_actions.map((item) => (
            <p key={item} className="text-sm">
              {item}
            </p>
          ))}
        </CardContent>
      </Card>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Recommended jobs</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            {dashboard.recommended_jobs.length === 0 ? (
              <p className="text-sm text-muted-foreground">
                No recommendations yet. Existing jobs will appear here once they are in the database.
              </p>
            ) : (
              dashboard.recommended_jobs.map((job) => (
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
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Pending follow-ups</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            {dashboard.pending_follow_ups.length === 0 ? (
              <p className="text-sm text-muted-foreground">No follow-ups due</p>
            ) : (
              dashboard.pending_follow_ups.map((item) => (
                <div key={item.id} className="rounded-lg border p-4">
                  <p className="font-medium">{item.title}</p>
                  <p className="text-sm text-muted-foreground">
                    {item.company || "Unknown company"} · {item.follow_up_date}
                  </p>
                </div>
              ))
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  )
}

function StatCard({ label, value }: { label: string; value: number }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-sm font-medium text-muted-foreground">{label}</CardTitle>
      </CardHeader>
      <CardContent>
        <p className="text-3xl font-semibold">{value}</p>
      </CardContent>
    </Card>
  )
}

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Link, useNavigate, useParams } from "react-router-dom"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { api } from "@/lib/api"
import type { Job } from "@/lib/types"

export function JobDetailPage() {
  const { jobId } = useParams()
  const navigate = useNavigate()
  const queryClient = useQueryClient()

  const jobQuery = useQuery({
    queryKey: ["jobs", jobId],
    enabled: Boolean(jobId),
    queryFn: () => api<Job>(`/api/v1/me/jobs/${jobId}`),
  })

  const refresh = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["jobs"] }),
      queryClient.invalidateQueries({ queryKey: ["dashboard"] }),
      queryClient.invalidateQueries({ queryKey: ["applications"] }),
    ])
  }

  const actionMutation = useMutation({
    mutationFn: (payload: { shortlisted?: boolean; ignored?: boolean }) =>
      api(`/api/v1/me/jobs/${jobId}/actions`, {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: refresh,
  })

  const trackMutation = useMutation({
    mutationFn: () =>
      api("/api/v1/me/applications", {
        method: "POST",
        body: JSON.stringify({ job_id: Number(jobId), status: "shortlisted" }),
      }),
    onSuccess: async () => {
      await refresh()
      navigate("/applications")
    },
  })

  if (jobQuery.isLoading) {
    return <p className="text-sm text-muted-foreground">Loading job...</p>
  }
  if (jobQuery.isError) {
    return <p className="text-sm text-destructive">{jobQuery.error.message}</p>
  }

  const job = jobQuery.data
  if (!job) return null

  return (
    <div className="space-y-6">
      <Button type="button" variant="outline" asChild>
        <Link to="/jobs">Back</Link>
      </Button>
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">{job.title || "Untitled"}</h1>
        <p className="text-sm text-muted-foreground">
          {[job.company, job.location, job.site].filter(Boolean).join(" · ")}
        </p>
        <p className="mt-3 text-sm font-semibold">Match score {job.match_score ?? "-"}</p>
      </div>
      <div className="flex flex-wrap gap-1.5">
        {job.matching_skills.map((skill) => (
          <Badge key={skill} variant="outline">
            {skill}
          </Badge>
        ))}
      </div>
      {job.reason ? <p className="text-sm text-muted-foreground">{job.reason}</p> : null}
      <div className="flex flex-wrap gap-2">
        <Button
          type="button"
          variant="outline"
          disabled={actionMutation.isPending}
          onClick={() => actionMutation.mutate({ shortlisted: !job.shortlisted })}
        >
          {job.shortlisted ? "Unshortlist" : "Shortlist"}
        </Button>
        <Button
          type="button"
          variant="outline"
          disabled={actionMutation.isPending}
          onClick={() => actionMutation.mutate({ ignored: true })}
        >
          Ignore
        </Button>
        <Button type="button" disabled={trackMutation.isPending} onClick={() => trackMutation.mutate()}>
          Track application
        </Button>
        {job.job_url ? (
          <Button type="button" variant="outline" asChild>
            <a href={job.job_url} target="_blank" rel="noreferrer">
              Open posting
            </a>
          </Button>
        ) : null}
      </div>
      <Card>
        <CardContent>
          <pre className="whitespace-pre-wrap font-sans text-sm leading-6">
            {job.description || "No description available."}
          </pre>
        </CardContent>
      </Card>
    </div>
  )
}

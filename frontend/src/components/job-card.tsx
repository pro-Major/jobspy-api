import { Link } from "react-router-dom"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import type { Job } from "@/lib/types"

type JobCardProps = {
  job: Job
  busy?: boolean
  onShortlist: (job: Job) => void
  onIgnore: (job: Job) => void
  onTrack: (job: Job) => void
}

export function JobCard({ job, busy, onShortlist, onIgnore, onTrack }: JobCardProps) {
  return (
    <article className="space-y-3 rounded-lg border p-4">
      <div className="flex items-start justify-between gap-4">
        <div>
          <Link to={`/jobs/${job.id}`} className="font-medium hover:underline">
            {job.title || "Untitled"}
          </Link>
          <p className="text-sm text-muted-foreground">
            {[job.company, job.location, job.site].filter(Boolean).join(" · ")}
          </p>
        </div>
        <div className="text-right text-sm font-semibold">{job.match_score ?? "-"}</div>
      </div>
      {job.matching_skills.length > 0 ? (
        <div className="flex flex-wrap gap-1.5">
          {job.matching_skills.map((skill) => (
            <Badge key={skill} variant="outline">
              {skill}
            </Badge>
          ))}
        </div>
      ) : null}
      {job.reason ? <p className="text-sm text-muted-foreground">{job.reason}</p> : null}
      <div className="flex flex-wrap gap-2">
        <Button type="button" variant="outline" size="sm" disabled={busy} onClick={() => onShortlist(job)}>
          {job.shortlisted ? "Unshortlist" : "Shortlist"}
        </Button>
        <Button type="button" variant="outline" size="sm" disabled={busy} onClick={() => onIgnore(job)}>
          Ignore
        </Button>
        <Button type="button" size="sm" disabled={busy} onClick={() => onTrack(job)}>
          Track application
        </Button>
        {job.job_url ? (
          <Button type="button" variant="outline" size="sm" asChild>
            <a href={job.job_url} target="_blank" rel="noreferrer">
              Open posting
            </a>
          </Button>
        ) : null}
      </div>
    </article>
  )
}

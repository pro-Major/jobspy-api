import { useState, type FormEvent } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select } from "@/components/ui/select"
import { Textarea } from "@/components/ui/textarea"
import { api } from "@/lib/api"
import { APPLICATION_STATUSES, type Application } from "@/lib/types"

type ApplicationsResponse = {
  statuses: string[]
  count: number
  applications: Application[]
}

export function ApplicationsPage() {
  const queryClient = useQueryClient()
  const [error, setError] = useState("")
  const applicationsQuery = useQuery({
    queryKey: ["applications"],
    queryFn: () => api<ApplicationsResponse>("/api/v1/me/applications"),
  })

  const refresh = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["applications"] }),
      queryClient.invalidateQueries({ queryKey: ["dashboard"] }),
    ])
  }

  const createMutation = useMutation({
    mutationFn: (payload: { title: string; company: string; job_url: string; notes: string }) =>
      api("/api/v1/me/applications", {
        method: "POST",
        body: JSON.stringify({ ...payload, status: "applied", source: "manual" }),
      }),
    onSuccess: refresh,
  })

  const updateMutation = useMutation({
    mutationFn: ({ id, patch }: { id: number; patch: Partial<Application> }) =>
      api(`/api/v1/me/applications/${id}`, {
        method: "PATCH",
        body: JSON.stringify(patch),
      }),
    onSuccess: refresh,
  })

  async function onCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const formEl = event.currentTarget
    const form = new FormData(formEl)
    setError("")
    try {
      await createMutation.mutateAsync({
        title: String(form.get("title") || ""),
        company: String(form.get("company") || ""),
        job_url: String(form.get("job_url") || ""),
        notes: String(form.get("notes") || ""),
      })
      formEl.reset()
    } catch (err) {
      setError(err instanceof Error ? err.message : "Request failed")
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Applications</h1>
        <p className="text-sm text-muted-foreground">Track statuses, notes, and follow-up dates.</p>
      </div>
      <Card>
        <CardHeader>
          <CardTitle>Add external application</CardTitle>
        </CardHeader>
        <CardContent>
          <form className="grid gap-4 md:grid-cols-2" onSubmit={onCreate}>
            <div className="space-y-2">
              <Label htmlFor="title">Title</Label>
              <Input id="title" name="title" required />
            </div>
            <div className="space-y-2">
              <Label htmlFor="company">Company</Label>
              <Input id="company" name="company" />
            </div>
            <div className="space-y-2">
              <Label htmlFor="job_url">Job URL</Label>
              <Input id="job_url" name="job_url" />
            </div>
            <div className="space-y-2">
              <Label htmlFor="notes">Notes</Label>
              <Input id="notes" name="notes" />
            </div>
            {error ? <p className="text-sm text-destructive md:col-span-2">{error}</p> : null}
            <div>
              <Button type="submit" disabled={createMutation.isPending}>
                Add external application
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>
      {applicationsQuery.isLoading ? <p className="text-sm text-muted-foreground">Loading applications...</p> : null}
      {applicationsQuery.isError ? <p className="text-sm text-destructive">{applicationsQuery.error.message}</p> : null}
      <div className="space-y-3">
        {(applicationsQuery.data?.applications || []).length === 0 && !applicationsQuery.isLoading ? (
          <p className="text-sm text-muted-foreground">No applications yet</p>
        ) : (
          (applicationsQuery.data?.applications || []).map((item) => (
            <ApplicationCard
              key={item.id}
              item={item}
              busy={updateMutation.isPending}
              onUpdate={(patch) => updateMutation.mutate({ id: item.id, patch })}
            />
          ))
        )}
      </div>
    </div>
  )
}

function ApplicationCard({
  item,
  busy,
  onUpdate,
}: {
  item: Application
  busy: boolean
  onUpdate: (patch: Partial<Application>) => void
}) {
  const [notes, setNotes] = useState(item.notes || "")

  return (
    <Card>
      <CardHeader>
        <CardTitle>{item.title}</CardTitle>
        <p className="text-sm text-muted-foreground">
          {item.company || "Unknown company"} · {item.status.replaceAll("_", " ")}
        </p>
      </CardHeader>
      <CardContent className="space-y-3">
        <div className="grid gap-3 md:grid-cols-2">
          <Select
            value={item.status}
            disabled={busy}
            onChange={(event) => onUpdate({ status: event.target.value })}
          >
            {APPLICATION_STATUSES.map((status) => (
              <option key={status} value={status}>
                {status.replaceAll("_", " ")}
              </option>
            ))}
          </Select>
          <Input
            type="date"
            value={item.follow_up_date || ""}
            disabled={busy}
            onChange={(event) => onUpdate({ follow_up_date: event.target.value || null })}
          />
        </div>
        <Textarea value={notes} onChange={(event) => setNotes(event.target.value)} />
        <Button type="button" variant="outline" disabled={busy} onClick={() => onUpdate({ notes })}>
          Save notes
        </Button>
      </CardContent>
    </Card>
  )
}

import { useState, type FormEvent } from "react"
import { useMutation, useQueryClient } from "@tanstack/react-query"

import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select } from "@/components/ui/select"
import { useAuth } from "@/hooks/use-auth"
import { api } from "@/lib/api"
import type { Resume } from "@/lib/types"

export function ProfilePage() {
  const { profile, resume } = useAuth()
  const queryClient = useQueryClient()
  const [error, setError] = useState("")
  const [saved, setSaved] = useState(false)

  const refresh = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["auth", "me"] }),
      queryClient.invalidateQueries({ queryKey: ["dashboard"] }),
      queryClient.invalidateQueries({ queryKey: ["jobs"] }),
    ])
  }

  const saveMutation = useMutation({
    mutationFn: (payload: Record<string, unknown>) =>
      api("/api/v1/me/profile", {
        method: "PUT",
        body: JSON.stringify(payload),
      }),
    onSuccess: refresh,
  })

  const uploadMutation = useMutation({
    mutationFn: (file: File) => {
      const body = new FormData()
      body.append("file", file)
      return api<Resume>("/api/v1/me/resume", { method: "POST", body })
    },
    onSuccess: refresh,
  })

  const split = (value: FormDataEntryValue | null) =>
    String(value || "")
      .split(",")
      .map((item) => item.trim())
      .filter(Boolean)

  async function onSave(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    setError("")
    setSaved(false)
    try {
      await saveMutation.mutateAsync({
        full_name: form.get("full_name"),
        skills: split(form.get("skills")),
        experience_years: form.get("experience_years") ? Number(form.get("experience_years")) : null,
        preferred_roles: split(form.get("preferred_roles")),
        expected_salary: form.get("expected_salary") ? Number(form.get("expected_salary")) : null,
        current_salary: form.get("current_salary") ? Number(form.get("current_salary")) : null,
        location: form.get("location"),
        notice_period_days: form.get("notice_period_days") ? Number(form.get("notice_period_days")) : null,
        work_mode: form.get("work_mode") || null,
        employment_type: form.get("employment_type") || null,
      })
      setSaved(true)
    } catch (err) {
      setError(err instanceof Error ? err.message : "Request failed")
    }
  }

  async function onUpload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const file = (event.currentTarget.elements.namedItem("file") as HTMLInputElement).files?.[0]
    if (!file) return
    setError("")
    try {
      await uploadMutation.mutateAsync(file)
    } catch (err) {
      setError(err instanceof Error ? err.message : "Request failed")
    }
  }

  const extractedSkills = resume?.extracted_data?.skills || []

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Profile</h1>
        <p className="text-sm text-muted-foreground">Keep skills, preferences, and resume up to date.</p>
      </div>
      {error ? <p className="text-sm text-destructive">{error}</p> : null}
      {saved ? <p className="text-sm text-muted-foreground">Profile saved.</p> : null}
      <Card>
        <CardHeader>
          <CardTitle>Details</CardTitle>
        </CardHeader>
        <CardContent>
          <form key={profile?.updated_at || "profile"} className="grid gap-4 md:grid-cols-2" onSubmit={onSave}>
            <Field label="Full name" name="full_name" defaultValue={profile?.full_name || ""} />
            <Field label="Location" name="location" defaultValue={profile?.location || ""} />
            <Field label="Skills (comma separated)" name="skills" defaultValue={(profile?.skills || []).join(", ")} />
            <Field
              label="Preferred roles"
              name="preferred_roles"
              defaultValue={(profile?.preferred_roles || []).join(", ")}
            />
            <Field
              label="Experience years"
              name="experience_years"
              type="number"
              step="0.5"
              defaultValue={profile?.experience_years ?? ""}
            />
            <Field
              label="Notice period (days)"
              name="notice_period_days"
              type="number"
              defaultValue={profile?.notice_period_days ?? ""}
            />
            <Field
              label="Expected salary"
              name="expected_salary"
              type="number"
              defaultValue={profile?.expected_salary ?? ""}
            />
            <Field
              label="Current salary"
              name="current_salary"
              type="number"
              defaultValue={profile?.current_salary ?? ""}
            />
            <div className="space-y-2">
              <Label htmlFor="work_mode">Work mode</Label>
              <Select id="work_mode" name="work_mode" defaultValue={profile?.work_mode || ""}>
                <option value="">Any</option>
                <option value="remote">Remote</option>
                <option value="hybrid">Hybrid</option>
                <option value="onsite">Onsite</option>
              </Select>
            </div>
            <div className="space-y-2">
              <Label htmlFor="employment_type">Employment type</Label>
              <Select id="employment_type" name="employment_type" defaultValue={profile?.employment_type || ""}>
                <option value="">Any</option>
                <option value="fulltime">Full time</option>
                <option value="parttime">Part time</option>
                <option value="contract">Contract</option>
                <option value="internship">Internship</option>
              </Select>
            </div>
            <div>
              <Button type="submit" disabled={saveMutation.isPending}>
                Save profile
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Resume</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <p className="text-sm text-muted-foreground">
            {resume ? `Current file: ${resume.filename}` : "Upload a PDF or DOCX resume."}
          </p>
          <form className="space-y-3" onSubmit={onUpload}>
            <Input name="file" type="file" accept=".pdf,.docx" required />
            <Button type="submit" disabled={uploadMutation.isPending}>
              {uploadMutation.isPending ? "Uploading..." : "Upload and extract"}
            </Button>
          </form>
          {resume ? (
            <p className="text-sm text-muted-foreground">Extracted skills: {extractedSkills.join(", ") || "none"}</p>
          ) : null}
        </CardContent>
      </Card>
    </div>
  )
}

function Field({
  label,
  name,
  defaultValue,
  type = "text",
  step,
}: {
  label: string
  name: string
  defaultValue: string | number
  type?: string
  step?: string
}) {
  return (
    <div className="space-y-2">
      <Label htmlFor={name}>{label}</Label>
      <Input id={name} name={name} type={type} step={step} defaultValue={defaultValue} />
    </div>
  )
}

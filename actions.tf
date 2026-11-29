# A local registry contract for integrations exporting snapshots to actions.track.
# No provider, backend, resources, or remote state access is configured.
terraform {
  required_version = ">= 1.5.0, < 2.0.0"
}

variable "actions" {
  description = "Current action snapshots keyed by stable action ID; nullable values remain explicit."
  type = map(object({
    incident_id  = string
    service      = string
    title        = string
    owner        = string
    due_at       = string
    status       = string
    created_at   = string
    updated_at   = string
    completed_at = string
    verification = string
  }))
  default  = {}
  nullable = false

  validation {
    condition = alltrue([
      for id, action in var.actions :
      trimspace(id) != "" &&
      alltrue([for value in [action.incident_id, action.service, action.title] : try(trimspace(value) != "", false)]) &&
      contains(["open", "in_progress", "done", "cancelled"], action.status) &&
      can(timecmp(action.created_at, action.created_at)) && can(timecmp(action.updated_at, action.updated_at)) &&
      (action.due_at == null ? true : can(timecmp(action.due_at, action.due_at))) &&
      (action.completed_at == null ? true : can(timecmp(action.completed_at, action.completed_at))) &&
      (action.owner == null ? true : try(trimspace(action.owner) != "", false)) &&
      (action.verification == null ? true : try(trimspace(action.verification) != "", false))
    ])
    error_message = "Actions require stable IDs, supported status, nonempty text, and explicit timestamps."
  }

  validation {
    condition = alltrue([
      for action in values(var.actions) :
      (action.status == "done" ? alltrue([action.owner != null, action.completed_at != null, action.verification != null]) : action.completed_at == null) &&
      (action.status == "in_progress" ? action.owner != null : true)
    ])
    error_message = "In-progress actions need an owner; done actions need an owner, completion time, and verification."
  }
}

output "action_snapshot" {
  description = "Deterministically ordered JSON-ready snapshots; Python validates chronology and reporting time."
  value       = [for id in sort(keys(var.actions)) : merge(var.actions[id], { id = id })]
}

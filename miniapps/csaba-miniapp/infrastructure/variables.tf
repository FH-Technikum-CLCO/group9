variable "subscription_id" {
  description = "Subscription ID for the CloudBudget resources."
  type        = string

  validation {
    condition     = can(regex("^[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$", var.subscription_id))
    error_message = "Provide an Azure subscription ID in UUID format."
  }
}

variable "container_image" {
  description = "Public GHCR image by sha256 digest. Leave unset until the identity, roles, secret and image are ready."
  type        = string
  default     = null

  validation {
    condition     = var.container_image == null ? true : can(regex("^ghcr[.]io/[a-z0-9][a-z0-9-]*/[a-z0-9][a-z0-9._/-]*@sha256:[a-f0-9]{64}$", var.container_image))
    error_message = "Use a public GHCR image in the form ghcr.io/owner/image@sha256:<64 lowercase hex characters>."
  }
}

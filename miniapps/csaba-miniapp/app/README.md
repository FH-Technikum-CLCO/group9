# CloudBudget

CloudBudget is a Flask expense tracker for the university Cloud Computing mini app. The dashboard shows monthly spending, budget balance, a category doughnut chart, and transaction history.

## Run locally

Install Python 3.10 or later. From the repository root in PowerShell, run these commands.

```powershell
cd miniapps/csaba-miniapp/app
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m flask --app app run
```

Open <http://127.0.0.1:5000/>. On macOS or Linux, use `python3` to create the environment and `.venv/bin/python` for the other Python commands.

On first startup, CloudBudget creates `instance/cloudbudget.sqlite3` and loads six fictional expenses and a €950 budget for the current month. Set `$env:CLOUDBUDGET_DEMO = "0"` before starting with a fresh database to skip sample data. The app is designed for local single-user use. It generates a session signing key at startup, so reload any open form after restarting.

## Use the dashboard

- Choose a month and select **Apply filters** to see its budget, spending breakdown, and transaction history.
- Choose a category to narrow the transaction history. The spending and budget cards still cover the whole month.
- Select **Set budget** or **Edit budget** to save an amount for that month.
- Use **Add expense**, **Edit**, or **Delete** to manage transactions. Amounts accept a decimal point or comma, such as `12.50` or `12,50`.

## Run the tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The tests use temporary SQLite files and cover expense creation, editing across months, deletion, filtering, budget math, validation, form tokens, and sample-data behavior.

## Azure runtime

CloudBudget runs on Azure Container Apps in France Central. The Consumption app has HTTPS ingress, one replica at most, and scales down to zero. Each replica uses 0.25 vCPU and 0.5 GiB RAM. Docker runs Python 3.12 and Gunicorn as a non-root user on port 8000. The Docker context admits only the runtime source, static files, templates, and dependency manifest.

SQLite is the default when you run Flask locally. In Azure, Terraform supplies the table endpoint, table names, `CLOUDBUDGET_STORAGE=azure`, and the user-assigned managed identity client ID via `AZURE_CLIENT_ID`. Container Apps resolves the versionless Key Vault reference to `cloudbudget-flask` and injects it as `CLOUDBUDGET_SECRET_KEY`. Startup rejects missing or invalid required configuration. Azure data request failures return HTTP 503. Azure and local data are separate. Public demo visitors share the same dataset, so use fictional entries only.

## Validate locally

From the repository root in PowerShell, run these checks without signing in to Azure. Terraform may download providers from its public registry.

```powershell
Set-Location miniapps/csaba-miniapp/app
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
Set-Location ../infrastructure
terraform fmt -check -recursive
terraform init -backend=false -input=false
terraform validate
```

## Deploy after approval

Use Terraform 1.6 or later, Azure CLI, and Docker Desktop in Linux container mode. Work from `miniapps/csaba-miniapp/infrastructure` unless a step changes directories. Use the same Azure subscription UUID as the previous attempt. Verify `Microsoft.App` and `Microsoft.ManagedIdentity` are registered and that the subscription can create a Consumption environment and app in France Central.

The remote backend remains `rg-tf-state / terraformlabs2026 / tfstatelabs2 / group9-csaba-miniapp.tfstate` with Microsoft Entra authentication. The Terraform operator needs management permissions in the CloudBudget resource group, including permission to attach the new identity to the app, and **Storage Blob Data Contributor** on the existing state container.

### 1. Review the foundation plan

```powershell
az login
$env:TF_VAR_subscription_id = '<same-subscription-uuid-as-before>'
az account set --subscription $env:TF_VAR_subscription_id
Remove-Item Env:TF_VAR_container_image -ErrorAction SilentlyContinue
terraform init -reconfigure -input=false
terraform plan -out=cloudbudget-foundation.tfplan
if ($LASTEXITCODE -ne 0) { throw "Terraform plan failed" }
```

The first plan should create only the Container Apps environment and user-assigned identity. Confirm the five deployed resources appear with no changes. Use this function to check both migration plans before applying either.

```powershell
function Assert-CloudBudgetPlan {
    param([string]$Path, [string[]]$ExpectedCreates)

    $planJson = terraform show -json $Path
    if ($LASTEXITCODE -ne 0) { throw "Cannot read Terraform plan $Path" }
    $plan = $planJson | ConvertFrom-Json
    $existing = @(
        'azurerm_resource_group.app',
        'azapi_resource.storage',
        'azapi_resource.table["expenses"]',
        'azapi_resource.table["budgets"]',
        'azurerm_key_vault.app'
    )
    $managed = @($plan.resource_changes | Where-Object { $_.mode -eq 'managed' })
    foreach ($address in $existing) {
        $resource = $managed | Where-Object { $_.address -ceq $address }
        if ($null -eq $resource -or ($resource.change.actions -join ',') -ne 'no-op') {
            throw "Stop: $address must exist and have no changes."
        }
    }

    $changes = @($managed | Where-Object { ($_.change.actions -join ',') -ne 'no-op' })
    foreach ($change in $changes) {
        if (($change.change.actions -join ',') -ne 'create' -or
            $change.address -cnotin $ExpectedCreates) {
            throw "Stop: unexpected change for $($change.address)."
        }
    }
    $createdAddresses = @($changes | ForEach-Object { $_.address })
    foreach ($address in $ExpectedCreates) {
        if ($address -cnotin $createdAddresses) {
            throw "Stop: expected creation of $address."
        }
    }
}

Assert-CloudBudgetPlan -Path cloudbudget-foundation.tfplan -ExpectedCreates @(
    'azurerm_container_app_environment.app',
    'azurerm_user_assigned_identity.app'
)
```

If the check fails, stop and investigate the plan. After approval, apply that saved plan and read the outputs.

```powershell
terraform apply cloudbudget-foundation.tfplan
if ($LASTEXITCODE -ne 0) { throw "Terraform apply failed" }
$resourceGroup = terraform output -raw resource_group_name
$storageAccount = terraform output -raw storage_account_name
$vault = terraform output -raw key_vault_name
$principalId = terraform output -raw managed_identity_principal_id
```

### 2. Grant the identity access and prepare the secret

Have an operator authorized to assign roles run the following in the same subscription, using the outputs above.

```powershell
$storageId = az storage account show --resource-group $resourceGroup --name $storageAccount --query id -o tsv
$vaultId = az keyvault show --resource-group $resourceGroup --name $vault --query id -o tsv
az role assignment create --assignee-object-id $principalId --assignee-principal-type ServicePrincipal --role 'Storage Table Data Contributor' --scope $storageId
az role assignment create --assignee-object-id $principalId --assignee-principal-type ServicePrincipal --role 'Key Vault Secrets User' --scope $vaultId
```

Allow time for Azure RBAC propagation. The GitHub deployment identity keeps its Contributor permissions. The human operator who creates the secret needs **Key Vault Secrets Officer** on the dedicated vault. [Table Storage RBAC](https://learn.microsoft.com/en-us/azure/storage/tables/assign-azure-role-data-access) · [Key Vault RBAC](https://learn.microsoft.com/en-us/azure/key-vault/general/rbac-guide)

Keep an existing enabled `cloudbudget-flask` secret if it already contains the intended signing value. Otherwise, in the Azure portal open the dedicated vault and choose **Objects → Secrets → Generate/Import → Manual**. Use `cloudbudget-flask` as the name and paste a cryptographically random value from a trusted password generator directly into the secret field. Use at least 48 random characters. Keep the value out of GitHub, Terraform, shell history, and logs. Terraform sends only the vault reference and identity resource ID to the Container App. [Container Apps Key Vault references](https://learn.microsoft.com/en-us/azure/container-apps/manage-secrets)

### 3. Publish the public GHCR image

The [CloudBudget image publishing workflow](../../../.github/workflows/csaba-miniapp.yml) runs on pushes to `feature/csaba-miniapp` that change this app or its workflow. It runs the Python tests, builds the Linux AMD64 image and publishes `ghcr.io/fh-technikum-clco/group9-cloudbudget:<commit-sha>`. The publish job uses the built-in `GITHUB_TOKEN` with `packages: write`. If this package already exists, grant `FH-Technikum-CLCO/group9` **Write** under the package's **Settings → Manage Actions access**. The organization must allow public packages. [GitHub Actions package permissions](https://docs.github.com/en/packages/managing-github-packages-using-github-actions-workflows/publishing-and-installing-a-package-with-github-actions)

After the workflow succeeds, copy the full `ghcr.io/fh-technikum-clco/group9-cloudbudget@sha256:…` reference from the run summary. A package admin can open **Packages → group9-cloudbudget → Package settings → Danger Zone → Change visibility → Public**. The image contents will be publicly downloadable. Azure can pull the public image anonymously without registry credentials. [GHCR visibility](https://docs.github.com/en/packages/learn-github-packages/configuring-a-packages-access-control-and-visibility)

In an environment without a GHCR login, confirm the digest pulls successfully and set the input for Stage 2.

```powershell
$imageDigest = '<paste the full GHCR digest reference from the run summary>'
docker pull --platform linux/amd64 $imageDigest
if ($LASTEXITCODE -ne 0) { throw 'Image pull failed. Check the digest and package visibility.' }
$env:TF_VAR_container_image = $imageDigest
```

### 4. Review the Container App plan

Run this stage after the roles have propagated, the secret is enabled, and the public image is available.

```powershell
terraform plan -out=cloudbudget-app.tfplan
if ($LASTEXITCODE -ne 0) { throw "Terraform plan failed" }
Assert-CloudBudgetPlan -Path cloudbudget-app.tfplan -ExpectedCreates @('azapi_resource.container_app[0]')
```

After approval, apply the saved plan. A cold start can delay the first request.

```powershell
terraform apply cloudbudget-app.tfplan
if ($LASTEXITCODE -ne 0) { throw "Terraform apply failed" }
$siteUrl = terraform output -raw website_url
$containerApp = terraform output -raw container_app_name
(Invoke-WebRequest -Uri $siteUrl).StatusCode
```

Add a fictional expense and budget and reload to verify persistence. If startup fails, check the Container App's **Log stream** in the Azure portal for image pull or Key Vault reference errors. Keep `TF_VAR_container_image` set for future plans. Unsetting it after creation proposes deleting the Container App. For later intentional image updates, review the plan for an app-only update.

## Expected cost

Azure Container Apps Consumption has a monthly free grant per subscription of 180,000 vCPU-seconds, 360,000 GiB-seconds, and 2 million requests. At the configured size, the compute grants correspond to 200 active replica-hours if the grant is otherwise unused. Compute usage is zero while the app is scaled to zero. Startup and scale-down time can count toward usage. No dedicated workload nodes, paid registry, or Log Analytics workspace are configured. The existing Table Storage, Key Vault, and state storage retain their usage-based costs. [Container Apps pricing](https://azure.microsoft.com/en-us/pricing/details/container-apps/) · [GitHub Packages pricing](https://docs.github.com/en/billing/concepts/product-billing/github-packages)

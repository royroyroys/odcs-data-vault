module "project_services" {
  source     = "../../modules/project_services"
  project_id = var.project_id
}

module "iam" {
  source      = "../../modules/iam"
  project_id  = var.project_id
  name_suffix = var.name_suffix

  depends_on = [module.project_services]
}

module "warehouse" {
  source               = "../../modules/warehouse"
  project_id           = var.project_id
  region               = var.region
  name_suffix          = var.name_suffix
  dataset_suffix       = var.dataset_suffix
  artifact_bucket_name = var.artifact_bucket_name

  depends_on = [module.project_services]
}

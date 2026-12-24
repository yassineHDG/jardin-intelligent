terraform {
  required_version = ">= 1.6.0"
  required_providers {
    kind = {
      source  = "tehcyx/kind"
      version = "~> 0.13.0"
    }
  }
}
provider "kind" {}

resource "kind_cluster" "jardin" {
  name           = "jardin-mlops"
  wait_for_ready = true
  kubeconfig_path = pathexpand("~/.kube/jardin-mlops")
  kind_config {
    kind        = "Cluster"
    api_version = "kind.x-k8s.io/v1alpha4"
    node {
      role = "control-plane"
    }
  }
}
output "cluster_name" {
  value = kind_cluster.jardin.name
}
output "kubeconfig_path" {
  value = pathexpand("~/.kube/jardin-mlops")
}

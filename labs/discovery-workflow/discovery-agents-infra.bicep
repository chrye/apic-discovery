// ========================================================
//  Discovery Workflow: Agent Compute Infrastructure
//  Deploys: ACR + Container Apps Environment
//  Containers for MCP servers are added incrementally
// ========================================================

// ------------------
//    PARAMETERS
// ------------------

@description('Location for all resources')
param location string = resourceGroup().location

// ------------------
//    RESOURCES
// ------------------

// ─── 1. Log Analytics Workspace (for ACA env) ───
module lawModule '../../modules/operational-insights/v1/workspaces.bicep' = {
  name: 'lawModule'
}

// ─── 2. Container Apps Environment + ACR ───
module acaEnvModule '../../modules/container-apps/v1/environment.bicep' = {
  name: 'acaEnvModule'
  params: {
    lawId: lawModule.outputs.id
    location: location
  }
}

// ------------------
//    OUTPUTS
// ------------------

output acaEnvId string = acaEnvModule.outputs.acaEnvId
output acaEnvName string = acaEnvModule.outputs.acaEnvName
output acrName string = acaEnvModule.outputs.acrName
output acrLoginServer string = acaEnvModule.outputs.acrLoginServer
output acrUsername string = acaEnvModule.outputs.acrUsername

@secure()
output acrPassword string = acaEnvModule.outputs.acrPassword

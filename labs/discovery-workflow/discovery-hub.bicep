// ========================================================
//  Discovery Workflow: Hub Infrastructure
//  Deploys: Log Analytics, App Insights, APIM (Basicv2),
//           API Center (Free) with MCP + A2A environments
//  Single APIM + APIC for cost optimization
// ========================================================

// ------------------
//    PARAMETERS
// ------------------

@description('APIM SKU — Basicv2 is cheapest v2 tier supporting MCP API type')
param apimSku string = 'Basicv2'

@description('APIM name (must be globally unique)')
param apimName string

@description('APIM location')
param apimLocation string = resourceGroup().location

@description('APIM subscriptions config')
param apimSubscriptionsConfig array = []

@description('API Center name (must be globally unique)')
param apicServiceName string

@description('API Center location')
param apicLocation string = resourceGroup().location

@description('API Center SKU — Free tier supports up to 5 APIs')
param apicSku string = 'Free'

// ------------------
//    RESOURCES
// ------------------

// ─── 1. Log Analytics Workspace ───
module lawModule '../../modules/operational-insights/v1/workspaces.bicep' = {
  name: 'lawModule'
}

// ─── 2. Application Insights ───
module appInsightsModule '../../modules/monitor/v1/appinsights.bicep' = {
  name: 'appInsightsModule'
  params: {
    lawId: lawModule.outputs.id
    customMetricsOptedInType: 'WithDimensions'
  }
}

// ─── 3. API Management (central gateway) ───
module apimModule '../../modules/apim/v2/apim.bicep' = {
  name: 'apimModule'
  params: {
    apimSku: apimSku
    apimName: apimName
    location: apimLocation
    apimSubscriptionsConfig: apimSubscriptionsConfig
    lawId: lawModule.outputs.id
    appInsightsId: appInsightsModule.outputs.id
    appInsightsInstrumentationKey: appInsightsModule.outputs.instrumentationKey
  }
}

// ─── 4. API Center (central catalog) ───
resource apiCenterService 'Microsoft.ApiCenter/services@2024-06-01-preview' = {
  name: apicServiceName
  location: apicLocation
  sku: {
    name: apicSku
  }
}

resource apiCenterWorkspace 'Microsoft.ApiCenter/services/workspaces@2024-06-01-preview' = {
  parent: apiCenterService
  name: 'default'
  properties: {
    title: 'Default workspace'
    description: 'Central discovery workspace for MCP tools and A2A agents'
  }
}

// MCP environment — for MCP server registrations
resource mcpEnvironment 'Microsoft.ApiCenter/services/workspaces/environments@2024-06-01-preview' = {
  parent: apiCenterWorkspace
  name: 'mcp'
  properties: {
    title: 'MCP Servers'
    description: 'Model Context Protocol servers'
    kind: 'mcp'
    server: {
      managementPortalUri: [
        'https://portal.azure.com/'
      ]
      type: 'other'
    }
  }
}

// A2A environment — for A2A agent registrations
resource a2aEnvironment 'Microsoft.ApiCenter/services/workspaces/environments@2024-06-01-preview' = {
  parent: apiCenterWorkspace
  name: 'a2a'
  properties: {
    title: 'A2A Agents'
    description: 'Agent-to-Agent protocol agents'
    kind: 'a2a'
    server: {
      managementPortalUri: [
        'https://portal.azure.com/'
      ]
      type: 'other'
    }
  }
}

// ------------------
//    OUTPUTS
// ------------------

output apimServiceId string = apimModule.outputs.id
output apimServiceName string = apimModule.outputs.name
output apimGatewayUrl string = apimModule.outputs.gatewayUrl
output apimSubscriptions array = apimModule.outputs.apimSubscriptions
output apicServiceName string = apiCenterService.name
output mcpEnvironmentName string = mcpEnvironment.name
output a2aEnvironmentName string = a2aEnvironment.name
output lawId string = lawModule.outputs.id
output appInsightsId string = appInsightsModule.outputs.id
output appInsightsName string = appInsightsModule.outputs.applicationInsightsName

// ========================================================
//  Discovery Workflow: Add MCP Server (Generic)
//  Registers an MCP proxy in central APIM + APIC
//  Reusable for any MCP server — just pass different params
// ========================================================

// ------------------
//    PARAMETERS
// ------------------

@description('Central APIM name')
param apimName string

@description('Central APIC name')
param apicServiceName string

@description('MCP server identifier (e.g., weather-mcp)')
param mcpName string

@description('Display name for the MCP server')
param mcpDisplayName string

@description('Description of the MCP server')
param mcpDescription string

@description('Container URL with mount path (e.g., https://fqdn/weather)')
param mcpServiceURL string

@description('APIM gateway path for this MCP (e.g., weather-mcp)')
param mcpPath string = mcpName

// ------------------
//    RESOURCES
// ------------------

// ─── 1. APIM MCP Proxy (Streamable HTTP) ───
module mcpProxy '../../modules/apim-streamable-mcp/api.bicep' = {
  name: '${mcpName}-proxy'
  params: {
    apimServiceName: apimName
    MCPServiceURL: mcpServiceURL
    MCPPath: mcpPath
  }
}

// ─── 2. App Insights Diagnostics for MCP API ───
resource mcpDiagnostics 'Microsoft.ApiManagement/service/apis/diagnostics@2022-08-01' = {
  name: '${apimName}/${mcpPath}-mcp-tools/applicationinsights'
  properties: {
    alwaysLog: 'allErrors'
    httpCorrelationProtocol: 'W3C'
    logClientIp: true
    loggerId: resourceId(resourceGroup().name, 'Microsoft.ApiManagement/service/loggers', apimName, 'appinsights-logger')
    metrics: true
    verbosity: 'verbose'
    sampling: {
      samplingType: 'fixed'
      percentage: 100
    }
  }
  dependsOn: [
    mcpProxy
  ]
}

// ─── 3. APIC Registration ───
resource apiCenterService 'Microsoft.ApiCenter/services@2024-06-01-preview' existing = {
  name: apicServiceName
}

resource apiCenterWorkspace 'Microsoft.ApiCenter/services/workspaces@2024-06-01-preview' existing = {
  parent: apiCenterService
  name: 'default'
}

resource apim 'Microsoft.ApiManagement/service@2024-06-01-preview' existing = {
  name: apimName
}

resource apiCenterMCP 'Microsoft.ApiCenter/services/workspaces/apis@2024-06-01-preview' = {
  parent: apiCenterWorkspace
  name: mcpName
  properties: {
    title: mcpDisplayName
    kind: 'mcp'
    lifecycleState: 'production'
    externalDocumentation: [
      {
        description: 'Install in VS Code'
        title: 'Install in VS Code'
        url: 'https://insiders.vscode.dev/redirect/mcp/install?name=${mcpName}&config={"type":"sse","url":"${apim.properties.gatewayUrl}/${mcpPath}/mcp"}'
      }
    ]
    summary: mcpDescription
    description: '${mcpDescription}. Containerized FastMCP server on Azure Container Apps, proxied through APIM.'
  }
  dependsOn: [
    mcpProxy
  ]
}

resource mcpVersion 'Microsoft.ApiCenter/services/workspaces/apis/versions@2024-06-01-preview' = {
  parent: apiCenterMCP
  name: '1-0-0'
  properties: {
    title: '1.0.0'
    lifecycleStage: 'production'
  }
}

resource mcpDefinition 'Microsoft.ApiCenter/services/workspaces/apis/versions/definitions@2024-06-01-preview' = {
  parent: mcpVersion
  name: '${mcpName}-definition'
  properties: {
    description: '${mcpDisplayName} Definition'
    title: '${mcpDisplayName} Definition'
  }
}

resource mcpDeployment 'Microsoft.ApiCenter/services/workspaces/apis/deployments@2024-06-01-preview' = {
  parent: apiCenterMCP
  name: '${mcpName}-deployment'
  properties: {
    description: '${mcpDisplayName} deployment via APIM gateway'
    title: '${mcpDisplayName} Deployment'
    environmentId: '/workspaces/default/environments/mcp'
    definitionId: '/workspaces/${apiCenterWorkspace.name}/apis/${apiCenterMCP.name}/versions/${mcpVersion.name}/definitions/${mcpDefinition.name}'
    state: 'active'
    server: {
      runtimeUri: [
        '${apim.properties.gatewayUrl}/${mcpPath}'
      ]
    }
  }
}

// ------------------
//    OUTPUTS
// ------------------

output mcpApiName string = '${mcpPath}-mcp-tools'
output mcpEndpoint string = '${apim.properties.gatewayUrl}/${mcpPath}/mcp'
output mcpApicName string = apiCenterMCP.name

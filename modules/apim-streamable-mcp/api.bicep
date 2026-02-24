param apimServiceName string
param MCPServiceURL string
param MCPPath string = 'weather'

resource apim 'Microsoft.ApiManagement/service@2024-06-01-preview' existing = {
  name: apimServiceName
}

// NOTE: Using REST-type API instead of MCP-type to avoid APIM's passThroughMcp
// ProtocolViolation (Content length mismatch) bug with SSE responses from browser CORS requests.
// MCP is just HTTP POST with JSON-RPC body — a REST proxy works identically.

resource mcp 'Microsoft.ApiManagement/service/apis@2024-06-01-preview' = {
  parent: apim
  name: '${MCPPath}-mcp-tools'
  properties: {
    displayName: '${MCPPath} MCP Tools'
    type: 'http'
    subscriptionRequired: false
    serviceUrl: '${MCPServiceURL}/mcp'
    path: MCPPath
    protocols: [
      'https'
    ]
    authenticationSettings: {
      oAuth2AuthenticationSettings: []
      openidAuthenticationSettings: []
    }
    subscriptionKeyParameterNames: {
      header: 'api-key'
      query: 'subscription-key'
    }
    isCurrent: true
  }
}

resource mcpPostOp 'Microsoft.ApiManagement/service/apis/operations@2024-06-01-preview' = {
  parent: mcp
  name: 'mcp-post'
  properties: {
    displayName: 'MCP POST'
    method: 'POST'
    urlTemplate: '/'
  }
}

resource APIPolicy 'Microsoft.ApiManagement/service/apis/policies@2021-12-01-preview' = {
  parent: mcp
  name: 'policy'
  properties: {
    value: loadTextContent('policy.xml')
    format: 'rawxml'
  }
}




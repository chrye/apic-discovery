// ========================================================
//  Discovery Workflow: Add Title A2A Agent
//  Deploys Title Agent A2A server into central APIM + APIC
//  No compute needed — logic is APIM policy-only
// ========================================================

// ------------------
//    PARAMETERS
// ------------------

@description('Central APIM name')
param apimServiceName string

@description('Central APIC name')
param apicServiceName string

// ------------------
//    RESOURCES
// ------------------

module titleA2AModule '../mcp-from-api/src/title-agent/a2a-server/a2a.bicep' = {
  name: 'titleA2AModule'
  params: {
    apimServiceName: apimServiceName
    apicServiceName: apicServiceName
    environmentName: 'a2a'
  }
}

// ------------------
//    OUTPUTS
// ------------------

output titleAgentEndpoint string = titleA2AModule.outputs.endpoint
output titleAgentCardEndpoint string = titleA2AModule.outputs.agentCardEndpoint
output titleAgentName string = titleA2AModule.outputs.name

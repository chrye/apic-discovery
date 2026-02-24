// ========================================================
//  Discovery Workflow: Add Summary A2A Agent
//  Deploys Summary Agent A2A server into central APIM + APIC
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

module summaryA2AModule '../mcp-from-api/src/summary-agent/a2a-server/a2a.bicep' = {
  name: 'summaryA2AModule'
  params: {
    apimServiceName: apimServiceName
    apicServiceName: apicServiceName
    environmentName: 'a2a'
  }
}

// ------------------
//    OUTPUTS
// ------------------

output summaryAgentEndpoint string = summaryA2AModule.outputs.endpoint
output summaryAgentCardEndpoint string = summaryA2AModule.outputs.agentCardEndpoint
output summaryAgentName string = summaryA2AModule.outputs.name

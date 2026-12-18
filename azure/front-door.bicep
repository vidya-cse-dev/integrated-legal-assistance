targetScope = 'resourceGroup'

@description('Azure region for the Front Door profile.')
param location string = 'global'

@description('Front Door profile name.')
param profileName string = 'nyayamarga-front-door'

@description('Front Door endpoint name.')
param endpointName string = 'nyayamarga'

@description('Azure Static Web Apps origin hostname.')
param frontendOriginHost string

@description('Azure Container Apps backend origin hostname.')
param backendOriginHost string

resource profile 'Microsoft.Cdn/profiles@2023-05-01' = {
  name: profileName
  location: location
  sku: {
    name: 'Standard_AzureFrontDoor'
  }
}

resource endpoint 'Microsoft.Cdn/profiles/afdEndpoints@2023-05-01' = {
  parent: profile
  name: endpointName
  location: location
  properties: {
    enabledState: 'Enabled'
  }
}

resource frontendOriginGroup 'Microsoft.Cdn/profiles/originGroups@2023-05-01' = {
  parent: profile
  name: 'frontend'
  properties: {
    loadBalancingSettings: {
      sampleSize: 4
      successfulSamplesRequired: 3
      additionalLatencyInMilliseconds: 50
    }
    healthProbeSettings: {
      probePath: '/'
      probeRequestType: 'HEAD'
      probeProtocol: 'Https'
      probeIntervalInSeconds: 100
    }
  }
}

resource frontendOrigin 'Microsoft.Cdn/profiles/originGroups/origins@2023-05-01' = {
  parent: frontendOriginGroup
  name: 'frontend-origin'
  properties: {
    hostName: frontendOriginHost
    httpPort: 80
    httpsPort: 443
    originHostHeader: frontendOriginHost
    priority: 1
    weight: 1000
    enabledState: 'Enabled'
  }
}

resource backendOriginGroup 'Microsoft.Cdn/profiles/originGroups@2023-05-01' = {
  parent: profile
  name: 'backend'
  properties: {
    loadBalancingSettings: {
      sampleSize: 4
      successfulSamplesRequired: 3
      additionalLatencyInMilliseconds: 50
    }
    healthProbeSettings: {
      probePath: '/health'
      probeRequestType: 'GET'
      probeProtocol: 'Https'
      probeIntervalInSeconds: 100
    }
  }
}

resource backendOrigin 'Microsoft.Cdn/profiles/originGroups/origins@2023-05-01' = {
  parent: backendOriginGroup
  name: 'backend-origin'
  properties: {
    hostName: backendOriginHost
    httpPort: 80
    httpsPort: 443
    originHostHeader: backendOriginHost
    priority: 1
    weight: 1000
    enabledState: 'Enabled'
  }
}

resource backendRoute 'Microsoft.Cdn/profiles/afdEndpoints/routes@2023-05-01' = {
  parent: endpoint
  name: 'backend'
  properties: {
    originGroup: {
      id: backendOriginGroup.id
    }
    patternsToMatch: [
      '/auth/*'
      '/court/*'
      '/admin/*'
      '/helpdesk/*'
      '/lawyer/*'
      '/api/*'
      '/health'
      '/openapi.json'
      '/docs/*'
      '/redoc/*'
    ]
    supportedProtocols: [
      'Https'
    ]
    forwardingProtocol: 'HttpsOnly'
    linkToDefaultDomain: 'Enabled'
    httpsRedirect: 'Enabled'
  }
}

resource frontendRoute 'Microsoft.Cdn/profiles/afdEndpoints/routes@2023-05-01' = {
  parent: endpoint
  name: 'frontend'
  properties: {
    originGroup: {
      id: frontendOriginGroup.id
    }
    patternsToMatch: [
      '/*'
    ]
    supportedProtocols: [
      'Https'
    ]
    forwardingProtocol: 'HttpsOnly'
    linkToDefaultDomain: 'Enabled'
    httpsRedirect: 'Enabled'
  }
}

output publicUrl string = 'https://${endpoint.properties.hostName}'

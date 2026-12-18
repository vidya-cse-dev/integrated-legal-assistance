targetScope = 'resourceGroup'

@description('Azure region for the Container App environment.')
param location string = resourceGroup().location

@description('Container App Environment name.')
param environmentName string = 'nyayamarga-container-env'

@description('Container App name.')
param containerAppName string = 'nyayamarga-api'

@description('Published backend container image.')
param containerImage string

@description('External MySQL host.')
param dbHost string

@description('External MySQL port.')
param dbPort int = 23709

@description('External MySQL database name.')
param dbName string = 'defaultdb'

@description('External MySQL user.')
param dbUser string = 'avnadmin'

@secure()
@description('External MySQL password.')
param dbPassword string

@secure()
@description('Aiven MySQL CA certificate PEM contents.')
param dbCaCert string

@secure()
@description('Production authentication token secret.')
param authTokenSecret string

@description('Exact frontend HTTPS origin.')
param corsOrigins string

@secure()
@description('Google Gemini API key.')
param geminiApiKey string

@description('Google Gemini model.')
param geminiModel string = 'gemini-3.5-flash-lite'

@secure()
@description('Optional Groq API key.')
param groqApiKey string = ''

resource managedEnvironment 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: environmentName
  location: location
  properties: {
    zoneRedundant: false
  }
}

resource containerApp 'Microsoft.App/containerApps@2024-03-01' = {
  name: containerAppName
  location: location
  properties: {
    managedEnvironmentId: managedEnvironment.id
    configuration: {
      activeRevisionsMode: 'Single'
      ingress: {
        external: true
        targetPort: 8000
        allowInsecure: false
        transport: 'auto'
      }
      secrets: [
        {
          name: 'db-password'
          value: dbPassword
        }
        {
          name: 'db-ca-cert'
          value: dbCaCert
        }
        {
          name: 'auth-token-secret'
          value: authTokenSecret
        }
        {
          name: 'gemini-api-key'
          value: geminiApiKey
        }
        {
          name: 'groq-api-key'
          value: groqApiKey
        }
      ]
    }
    template: {
      containers: [
        {
          name: 'nyayamarga-api'
          image: containerImage
          resources: {
            cpu: json('0.5')
            memory: '1Gi'
          }
          env: [
            {
              name: 'APP_ENV'
              value: 'production'
            }
            {
              name: 'PYTHONUNBUFFERED'
              value: '1'
            }
            {
              name: 'DB_HOST'
              value: dbHost
            }
            {
              name: 'DB_PORT'
              value: string(dbPort)
            }
            {
              name: 'DB_NAME'
              value: dbName
            }
            {
              name: 'DB_USER'
              value: dbUser
            }
            {
              name: 'DB_PASSWORD'
              secretRef: 'db-password'
            }
            {
              name: 'DB_SSL_REQUIRED'
              value: 'true'
            }
            {
              name: 'DB_CA_CERT'
              secretRef: 'db-ca-cert'
            }
            {
              name: 'AUTH_TOKEN_SECRET'
              secretRef: 'auth-token-secret'
            }
            {
              name: 'CORS_ORIGINS'
              value: corsOrigins
            }
            {
              name: 'GEMINI_API_KEY'
              secretRef: 'gemini-api-key'
            }
            {
              name: 'GEMINI_MODEL'
              value: geminiModel
            }
            {
              name: 'GROQ_API_KEY'
              secretRef: 'groq-api-key'
            }
          ]
          probes: [
            {
              type: 'Liveness'
              httpGet: {
                path: '/health'
                port: 8000
                scheme: 'HTTP'
              }
              initialDelaySeconds: 20
              periodSeconds: 30
              timeoutSeconds: 5
              failureThreshold: 3
            }
          ]
        }
      ]
      scale: {
        minReplicas: 0
        maxReplicas: 3
      }
    }
  }
}

output backendFqdn string = containerApp.properties.configuration.ingress.fqdn

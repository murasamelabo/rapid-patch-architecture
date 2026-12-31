using 'app/main.bicep'

param service = 'room-booking'
param environmentName = 'cae-room-booking'
param registryServer = '<REGISTRY>.azurecr.io'
param components = [
  { name: 'booking-api', tier: 'core', exposure: 'public', owner: 'app-team', dataClass: 'confidential' }
]
param images = {
  'booking-api': '<REGISTRY>.azurecr.io/booking-api@sha256:0000000000000000000000000000000000000000000000000000000000000000'
}

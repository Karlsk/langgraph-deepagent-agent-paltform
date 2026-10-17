import type { ProviderRowWithMeta } from '@/api/provider'
export function providerFixture(id=1): ProviderRowWithMeta { return {
 provider:{id,name:`provider-${id}`,type:'OPENAI',base_url:'https://fake.invalid/v1',api_key_masked:'****1234',enabled:true,created_by:'fixture',created_at:null,updated_at:null},
 model_count:0, health:{status:'UNKNOWN',last_check_at:null,last_success_at:null,fail_count:0,latency_ms:null,error_message:null},
} }

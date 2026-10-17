import {beforeEach,it,expect,vi} from 'vitest'
import {updateProvider,updateProviderModel,deleteProviderModel,hardDeleteProviderModel,testProviderConnection,discoverProviderModels} from '@/api/provider'
const http=vi.hoisted(()=>({get:vi.fn(),post:vi.fn(),patch:vi.fn(),del:vi.fn()}))
vi.mock('@/utils/request',()=>http)
beforeEach(()=>{vi.clearAllMocks();http.patch.mockResolvedValue({});http.del.mockResolvedValue(null);http.post.mockResolvedValue({})})
// The local owner must never be serialized as a provider/model field or query parameter.
it('keeps provider update payload exact and forwards ownership only as request context',async()=>{
 const current=()=>true;await updateProvider('provider/a',{type:'OLLAMA',base_url:'http://fake.invalid',enabled:false},current)
 expect(http.patch).toHaveBeenCalledExactlyOnceWith('/providers/provider%2Fa',{type:'OLLAMA',base_url:'http://fake.invalid',enabled:false},{isCurrent:current})
})
it('keeps model identity and zero/null/false payloads separate from local context',async()=>{
 const current=()=>true
 await updateProviderModel('provider/a','display/name',{model_id:'upstream-id',context_size:0,enabled:false},current)
 expect(http.patch).toHaveBeenLastCalledWith('/providers/provider%2Fa/models/display%2Fname',{model_id:'upstream-id',context_size:0,enabled:false},{isCurrent:current})
 await updateProviderModel('provider/a','display/name',{context_size:null},current)
 expect(http.patch).toHaveBeenLastCalledWith('/providers/provider%2Fa/models/display%2Fname',{context_size:null},{isCurrent:current})
 await deleteProviderModel('provider/a','display/name',current)
 expect(http.del).toHaveBeenCalledExactlyOnceWith('/providers/provider%2Fa/models/display%2Fname',{isCurrent:current})
})
it('retains exact permanent-delete query and confirmation header with an owner',async()=>{
 const current=()=>true;await hardDeleteProviderModel('provider/a','display/name',current)
 expect(http.del).toHaveBeenCalledExactlyOnceWith('/providers/provider%2Fa/models/display%2Fname',{params:{hard:true},headers:{'X-Confirm-Hard-Delete':'true'},isCurrent:current})
})
it('keeps bodyless test and discovery requests bodyless for unowned callers',async()=>{
 await testProviderConnection('provider/a');await discoverProviderModels('provider/a')
 expect(http.post.mock.calls).toEqual([['/providers/provider%2Fa/test'],['/providers/provider%2Fa/discover-models']])
})

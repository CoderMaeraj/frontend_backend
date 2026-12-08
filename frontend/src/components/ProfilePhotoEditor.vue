<template>
  <div class="photo-editor" :class="layout">
    <button type="button" class="avatar-btn" :disabled="busy" :aria-label="hasPhoto ? 'Change profile photo' : 'Upload profile photo'" @click="pick">
      <UiAvatar :src="auth.user?.avatar" :name="name || auth.user?.name || ''" :size="size" />
      <span class="overlay"><span v-if="busy" class="spinner" /><Camera v-else /></span>
    </button>

    <div class="controls">
      <slot />
      <div class="flex items-center gap-2 wrap" :class="{ 'justify-center': layout === 'vertical' }">
        <button type="button" class="btn btn-outline btn-sm" :disabled="busy" @click="pick">
          <Camera /> {{ hasPhoto ? 'Change photo' : 'Add photo' }}
        </button>
        <button v-if="hasPhoto" type="button" class="btn btn-ghost btn-sm del" :disabled="busy" @click="remove"><Trash2 /> Delete</button>
      </div>
      <p class="tiny muted">PNG, JPG, GIF or WebP, up to 2 MB.</p>
    </div>

    <input ref="fileInput" type="file" accept="image/png,image/jpeg,image/gif,image/webp" hidden @change="onFile" />
  </div>
</template>

<script setup>
// Upload / replace / delete the signed-in user's profile photo (POST/DELETE /account/photo, every role).
// Changes apply immediately and update the auth store, so every avatar in the app refreshes.
import { ref, computed } from 'vue'
import { Camera, Trash2 } from '@lucide/vue'
import UiAvatar from '@/components/ui/UiAvatar.vue'
import { accountApi } from '@/api'
import { useAuthStore } from '@/stores/auth'
import { useToast } from '@/composables/useToast'

defineProps({
  name: { type: String, default: '' },
  size: { type: Number, default: 96 },
  layout: { type: String, default: 'vertical' } // 'vertical' | 'horizontal'
})

const MAX_PHOTO_BYTES = 2 * 1024 * 1024
const auth = useAuthStore()
const toast = useToast()
const busy = ref(false)
const fileInput = ref(null)
const hasPhoto = computed(() => !!auth.user?.avatar)

function pick() {
  if (!busy.value) fileInput.value?.click()
}

async function onFile(e) {
  const file = e.target.files?.[0]
  e.target.value = '' // allow picking the same file again
  if (!file) return
  if (!file.type.startsWith('image/')) return toast.error('Choose an image file')
  if (file.size > MAX_PHOTO_BYTES) return toast.error('Photo must be at most 2 MB')
  const replacing = hasPhoto.value
  busy.value = true
  try {
    const { user } = await accountApi.uploadPhoto(file)
    auth.updateUser(user)
    toast.success(replacing ? 'Photo updated' : 'Photo added')
  } catch (err) {
    toast.error(err.message)
  } finally {
    busy.value = false
  }
}

async function remove() {
  if (!confirm('Delete your profile photo?')) return
  busy.value = true
  try {
    const { user } = await accountApi.removePhoto()
    auth.updateUser(user)
    toast.success('Photo deleted')
  } catch (err) {
    toast.error(err.message)
  } finally {
    busy.value = false
  }
}
</script>

<style scoped>
.photo-editor { display: flex; gap: 16px; }
.photo-editor.vertical { flex-direction: column; align-items: center; text-align: center; gap: 10px; }
.photo-editor.horizontal { align-items: center; flex-wrap: wrap; }
.controls { display: flex; flex-direction: column; gap: 6px; }
.vertical .controls { align-items: center; }
.avatar-btn { position: relative; padding: 0; border: 0; background: none; border-radius: 50%; cursor: pointer; }
.avatar-btn:disabled { cursor: progress; }
.avatar-btn:focus-visible { outline: 2px solid var(--primary); outline-offset: 3px; }
.overlay {
  position: absolute; inset: 0; border-radius: 50%; display: grid; place-items: center;
  background: rgba(0, 0, 0, 0.45); color: #fff; opacity: 0; transition: opacity 0.2s;
}
.overlay svg { width: 26%; height: 26%; max-width: 28px; max-height: 28px; }
.avatar-btn:hover .overlay, .avatar-btn:focus-visible .overlay, .avatar-btn:disabled .overlay { opacity: 1; }
.btn svg { width: 15px; height: 15px; }
.del { color: var(--danger); }
.del:hover:not(:disabled) { background: var(--danger-bg); }
</style>

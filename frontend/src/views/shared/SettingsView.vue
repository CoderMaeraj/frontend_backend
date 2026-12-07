<template>
  <div class="narrow">
    <div class="page-head">
      <div>
        <h1>Settings</h1>
        <p>Manage your account and notifications.</p>
      </div>
    </div>

    <div class="stack">
      <section class="card stack">
        <h3>Account</h3>

        <!-- Profile photo (every role) -->
        <div class="flex items-center gap-4 wrap">
          <UiAvatar :src="auth.user?.avatar" :name="form.name" :size="72" />
          <div class="grow">
            <b>{{ form.name }}</b>
            <p class="small muted">{{ roleLabel }}</p>
            <div class="flex items-center gap-2 mt-1 wrap">
              <button type="button" class="btn btn-outline btn-sm" :disabled="photoBusy" @click="fileInput.click()">
                <span v-if="photoBusy" class="spinner" /><template v-else><Camera /> {{ auth.user?.avatar ? 'Change photo' : 'Upload photo' }}</template>
              </button>
              <button v-if="auth.user?.avatar" type="button" class="btn btn-ghost btn-sm" :disabled="photoBusy" @click="removePhoto"><Trash2 /> Remove</button>
            </div>
            <p class="tiny muted mt-1">PNG, JPG, GIF or WebP, up to 2 MB.</p>
          </div>
          <input ref="fileInput" type="file" accept="image/png,image/jpeg,image/gif,image/webp" hidden @change="onPhoto" />
        </div>

        <!-- Name & email -->
        <form class="stack" @submit.prevent="saveAccount">
          <div class="grid grid-2">
            <div class="field"><label class="label" for="s-name">Full name</label><input id="s-name" v-model="form.name" class="input" :disabled="!canEdit" /></div>
            <div class="field">
              <label class="label" for="s-email">Email</label>
              <input id="s-email" :value="auth.user?.email" class="input" type="email" disabled />
              <span class="tiny muted">Your email is your sign-in id and cannot be changed.</span>
            </div>
          </div>
          <p v-if="!canEdit" class="small muted">The administrator's name and password are configured on the server.</p>
          <div v-else class="flex justify-end">
            <button class="btn btn-primary" :disabled="!form.name.trim() || form.name.trim() === auth.user?.name || savingAccount">
              <span v-if="savingAccount" class="spinner" /><template v-else>Save changes</template>
            </button>
          </div>
        </form>

        <!-- Password -->
        <form v-if="canEdit" class="stack" @submit.prevent="changePw">
          <div class="divider" />
          <h4>Change password</h4>
          <div class="grid grid-2">
            <div class="field"><label class="label" for="s-pw-cur">Current password</label><input id="s-pw-cur" v-model="pw.current" class="input" type="password" autocomplete="current-password" /></div>
            <div class="field">
              <label class="label" for="s-pw-new">New password</label>
              <input id="s-pw-new" v-model="pw.next" class="input" type="password" autocomplete="new-password" />
              <span class="tiny muted">At least 6 characters.</span>
            </div>
          </div>
          <div class="flex justify-end"><button class="btn btn-outline" :disabled="!pw.current || pw.next.length < 6 || savingPw"><span v-if="savingPw" class="spinner" /><template v-else>Update password</template></button></div>
        </form>
      </section>

      <div class="card">
        <h3>Notifications</h3>
        <p class="small muted mt-1">Notifications are not available yet.</p>
        <div class="stack mt-4">
          <div v-for="n in notifs" :key="n.key" class="row">
            <div class="grow"><b class="small">{{ n.label }}</b><p class="tiny muted">{{ n.text }}</p></div>
            <UiToggle v-model="n.on" disabled />
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { reactive, ref, computed } from 'vue'
import { Camera, Trash2 } from '@lucide/vue'
import UiAvatar from '@/components/ui/UiAvatar.vue'
import UiToggle from '@/components/ui/UiToggle.vue'
import { useAuthStore } from '@/stores/auth'
import { accountApi } from '@/api'
import { useToast } from '@/composables/useToast'

const MAX_PHOTO_BYTES = 2 * 1024 * 1024

const auth = useAuthStore()
const toast = useToast()
const roleLabel = computed(() => ({ student: 'Student', mentor: 'Mentor', admin: 'Programme Admin' })[auth.role])
const form = reactive({ name: auth.user?.name || '' })
const pw = reactive({ current: '', next: '' })
const notifs = reactive([
  { key: 'email', label: 'Email updates', text: 'Request and session updates by email', on: false },
  { key: 'reminder', label: 'Session reminders', text: 'A reminder 1 hour before each session', on: false },
  { key: 'news', label: 'New resources', text: 'When new guides are published', on: false }
])

// Name and password changes are for students and mentors (PATCH /account, PUT /account/password).
// Every role can upload a photo (POST/DELETE /account/photo).
const canEdit = computed(() => ['student', 'mentor'].includes(auth.role))
const savingAccount = ref(false)
const savingPw = ref(false)
const photoBusy = ref(false)
const fileInput = ref(null)

async function onPhoto(e) {
  const file = e.target.files?.[0]
  e.target.value = '' // allow picking the same file again
  if (!file) return
  if (!file.type.startsWith('image/')) return toast.error('Choose an image file')
  if (file.size > MAX_PHOTO_BYTES) return toast.error('Photo must be at most 2 MB')
  photoBusy.value = true
  try {
    const { user } = await accountApi.uploadPhoto(file)
    auth.updateUser(user)
    toast.success('Photo updated')
  } catch (err) {
    toast.error(err.message)
  } finally {
    photoBusy.value = false
  }
}

async function removePhoto() {
  photoBusy.value = true
  try {
    const { user } = await accountApi.removePhoto()
    auth.updateUser(user)
    toast.success('Photo removed')
  } catch (err) {
    toast.error(err.message)
  } finally {
    photoBusy.value = false
  }
}

async function saveAccount() {
  if (!canEdit.value) return
  savingAccount.value = true
  try {
    const { user } = await accountApi.update({ name: form.name })
    auth.updateUser(user)
    form.name = user.name
    toast.success('Account updated')
  } catch (e) {
    toast.error(e.message)
  } finally {
    savingAccount.value = false
  }
}

async function changePw() {
  savingPw.value = true
  try {
    await accountApi.changePassword(pw.current, pw.next)
    pw.current = ''
    pw.next = ''
    toast.success('Password updated')
  } catch (e) {
    toast.error(e.message)
  } finally {
    savingPw.value = false
  }
}
</script>

<style scoped>
.narrow { max-width: 820px; }
.row { display: flex; align-items: center; gap: 16px; }
</style>

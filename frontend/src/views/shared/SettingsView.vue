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
        <ProfilePhotoEditor layout="horizontal" :name="form.name" :size="72">
          <div><b>{{ form.name }}</b><p class="small muted">{{ roleLabel }}</p></div>
        </ProfilePhotoEditor>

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
        <p class="small muted mt-1">{{ canEdit ? `Emails go to ${auth.user?.email}.` : 'Notifications are not available yet.' }}</p>
        <div class="stack mt-4">
          <!-- Meeting reminder emails: saved straight away (PATCH /account { emailReminders }) -->
          <div v-if="canEdit" class="row">
            <div class="grow">
              <b class="small">Meeting reminders</b>
              <p class="tiny muted">An email a day before and an hour before each booked meeting</p>
            </div>
            <span v-if="savingReminders" class="spinner" />
            <UiToggle
              :model-value="remindersOn" :disabled="savingReminders"
              :aria-label="remindersOn ? 'Turn off meeting reminder emails' : 'Turn on meeting reminder emails'"
              @update:model-value="setReminders"
            />
          </div>
          <div v-for="n in notifs" :key="n.key" class="row">
            <div class="grow"><b class="small">{{ n.label }}</b><p class="tiny muted">{{ n.text }} · not available yet</p></div>
            <UiToggle v-model="n.on" disabled />
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { reactive, ref, computed } from 'vue'
import ProfilePhotoEditor from '@/components/ProfilePhotoEditor.vue'
import UiToggle from '@/components/ui/UiToggle.vue'
import { useAuthStore } from '@/stores/auth'
import { accountApi } from '@/api'
import { useToast } from '@/composables/useToast'

const auth = useAuthStore()
const toast = useToast()
const roleLabel = computed(() => ({ student: 'Student', mentor: 'Mentor', admin: 'Programme Admin' })[auth.role])
const form = reactive({ name: auth.user?.name || '' })
const pw = reactive({ current: '', next: '' })
const notifs = reactive([
  { key: 'email', label: 'Email updates', text: 'Request and session updates by email', on: false },
  { key: 'news', label: 'New resources', text: 'When new guides are published', on: false }
])

// Meeting reminder emails (on unless the user turned them off; older sessions may lack the field)
const remindersOn = computed(() => auth.user?.emailReminders !== false)
const savingReminders = ref(false)
async function setReminders(on) {
  savingReminders.value = true
  try {
    const { user } = await accountApi.update({ emailReminders: on })
    auth.updateUser(user)
    toast.success(on ? 'Meeting reminder emails turned on' : 'Meeting reminder emails turned off')
  } catch (e) {
    toast.error(e.message)
  } finally {
    savingReminders.value = false
  }
}

// Name and password changes are for students and mentors (PATCH /account, PUT /account/password).
// Every role can upload a photo (POST/DELETE /account/photo).
const canEdit = computed(() => ['student', 'mentor'].includes(auth.role))
const savingAccount = ref(false)
const savingPw = ref(false)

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

package io.github.gvd1024.htaalarms

import androidx.test.platform.app.InstrumentationRegistry
import io.github.gvd1024.htaalarms.core.DeltaState
import org.junit.Assert.assertEquals
import org.junit.Test

/** Runs on Android, next to all the tests of `core` (app/build.gradle.kts adds them). */
class StateOnDeviceTest {
    /** Every write needs `_todo.json`'s id: it must survive saving and loading. */
    @Test fun settingsFileIdIsKept() {
        val ctx = InstrumentationRegistry.getInstrumentation().targetContext
        State.edit(ctx) { it.folder = "Test"; it.delta = DeltaState("ROOT"); it.delta.files["CFG"] = DeltaState.File("_todo.json", "ROOT", "e1", "c1"); it.configId = "CFG"; it.folderFormat = 5 }
        val s = State.load(ctx)
        assertEquals("CFG", s.configId); assertEquals("_todo.json", s.delta.pathOf("CFG")); assertEquals(5, s.folderFormat)
    }
}

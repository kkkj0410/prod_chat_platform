package kr.co.fitview.api.app.domain.stat.interceptor

import kr.co.fitview.api.app.ControllerTestSupport
import org.assertj.core.api.Assertions.assertThat
import org.junit.jupiter.api.Assertions.*
import org.junit.jupiter.api.DisplayName
import org.mockito.ArgumentMatchers.anyLong
import org.mockito.kotlin.given
import org.mockito.kotlin.verify
import org.mockito.kotlin.verifyNoInteractions
import org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get
import org.springframework.test.web.servlet.result.MockMvcResultMatchers.status
import kotlin.test.Test

class StatInterceptorTest : ControllerTestSupport() {

    @DisplayName("성공한 요청은 API 통계를 기록한다.")
    @Test
    fun recordSuccessRequest() {
        // when // then
        mockMvc.perform(get("/api/v1/stat-test/success"))
            .andExpect(status().isOk())

        verify(statService).record("/api/v1/stat-test/success", "GET")
    }

    @DisplayName("실패한 요청은 API 통계를 기록하지 않는다.")
    @Test
    fun notRecordFailRequest() {
        // when // then
        mockMvc.perform(get("/api/v1/stat-test/fail"))
            .andExpect(status().isBadRequest())

        verifyNoInteractions(statService)
    }

    @DisplayName("/api로 시작하지 않는 요청은 API 통계를 기록하지 않는다.")
    @Test
    fun notRecordNonApiPrefixRequest() {
        // when // then
        mockMvc.perform(get("/stat-test/non-api"))
            .andExpect(status().isOk())

        verifyNoInteractions(statService)
    }

}
package kr.co.fitview.api.app.global.filter

import jakarta.servlet.http.Cookie
import kr.co.fitview.api.app.IntegrationTestSupport
import kr.co.fitview.api.app.domain.auth.constant.AuthConstant
import kr.co.fitview.api.app.global.config.JwtConfig
import kr.co.fitview.api.app.global.constant.JwtConstant
import kr.co.fitview.api.app.global.constant.SecurityConstant
import kr.co.fitview.api.app.global.cookie.CookieProvider
import kr.co.fitview.api.app.global.entity.Role
import kr.co.fitview.api.app.global.exception.GlobalException
import kr.co.fitview.api.app.global.exception.error.jwt.JwtErrorCode
import kr.co.fitview.api.app.global.id.TestIdGenerator
import kr.co.fitview.api.app.global.jwt.JwtTokenProvider
import kr.co.fitview.api.app.global.time.TestTime
import org.assertj.core.api.Assertions.assertThat
import org.assertj.core.api.Assertions.assertThatThrownBy
import org.assertj.core.api.ThrowingConsumer
import org.junit.jupiter.api.AfterEach
import org.junit.jupiter.api.DisplayName
import org.junit.jupiter.api.Test
import org.springframework.beans.factory.annotation.Autowired
import org.springframework.mock.web.MockFilterChain
import org.springframework.mock.web.MockHttpServletRequest
import org.springframework.mock.web.MockHttpServletResponse
import org.springframework.security.core.context.SecurityContextHolder
import org.springframework.util.AntPathMatcher
import java.time.LocalDateTime

class JwtAuthenticationFilterTest : IntegrationTestSupport() {

    companion object {
        private val antPathMatcher = AntPathMatcher()

        private fun toUri(pattern: String) = pattern
        .replace("/**", "/test")
        .replace("*", "v1")

        val PERMIT_ALL_URI = toUri(SecurityConstant.PERMIT_ALL_URIS.first())
        val DOCS_URI = toUri(SecurityConstant.DOCS_URIS.first())
        val PROTECTED_URI = toUri(SecurityConstant.USER_URIS.first())
    }

    @Autowired
    lateinit var jwtAuthenticationFilter: JwtAuthenticationFilter

    @Autowired
    lateinit var jwtTokenProvider: JwtTokenProvider

    @Autowired
    lateinit var jwtConfig: JwtConfig

    @AfterEach
    fun tearDown() {
        SecurityContextHolder.clearContext()
    }

    private fun createRequest(uri: String, accessToken: String? = null): MockHttpServletRequest {
        val request = MockHttpServletRequest("GET", uri)
        accessToken?.let {
            request.addHeader(AuthConstant.AUTH_HEADER, "${AuthConstant.TOKEN_PREFIX}$it")
        }
        return request
    }

    private fun createExpiredAccessToken(memberId: Long, role: Role): String {
        val expiredTokenProvider = JwtTokenProvider(
            jwtConfig,
            CookieProvider(),
            TestIdGenerator("test-uuid"),
            TestTime(LocalDateTime.of(2000, 1, 1, 0, 0, 0)),
        )
        return expiredTokenProvider.createAccessToken(memberId, role)
    }

    private fun currentAuthentication() = SecurityContextHolder.getContext().authentication

    @DisplayName("보호 경로에 유효한 액세스 토큰으로 요청하면 인증 정보가 세팅된다.")
    @Test
    fun protectedPathWithValidToken() {
        // given
        val accessToken = jwtTokenProvider.createAccessToken(123L, Role.USER)
        val request = createRequest(PROTECTED_URI, accessToken)
        val chain = MockFilterChain()

        // when
        jwtAuthenticationFilter.doFilter(request, MockHttpServletResponse(), chain)

        // then
        val authentication = currentAuthentication()
        assertThat(authentication).isNotNull
        assertThat(authentication.authorities.map { it.authority }).contains("ROLE_USER")
        assertThat(chain.request).isNotNull
    }

    @DisplayName("보호 경로에 토큰 없이 요청하면 인증 정보 없이 다음 필터로 넘어간다.")
    @Test
    fun protectedPathWithoutToken() {
        // given
        val request = createRequest(PROTECTED_URI)
        val chain = MockFilterChain()

        // when
        jwtAuthenticationFilter.doFilter(request, MockHttpServletResponse(), chain)

        // then
        assertThat(currentAuthentication()).isNull()
        assertThat(chain.request).isNotNull
    }

    @DisplayName("보호 경로에 만료된 액세스 토큰으로 요청하면 예외가 발생한다.")
    @Test
    fun protectedPathWithExpiredToken() {
        // given
        val expiredToken = createExpiredAccessToken(123L, Role.USER)
        val request = createRequest(PROTECTED_URI, expiredToken)
        val chain = MockFilterChain()

        // when & then
        assertThatThrownBy {
            jwtAuthenticationFilter.doFilter(request, MockHttpServletResponse(), chain)
        }
            .isInstanceOf(GlobalException::class.java)
            .satisfies(ThrowingConsumer { ex ->
                assertThat((ex as GlobalException).errorCode).isEqualTo(JwtErrorCode.JWT_TOKEN_INVALID)
            })
        assertThat(chain.request).isNull()
    }

    @DisplayName("보호 경로에 유효하지 않은 액세스 토큰으로 요청하면 예외가 발생한다.")
    @Test
    fun protectedPathWithInvalidToken() {
        // given
        val request = createRequest(PROTECTED_URI, "failToken")
        val chain = MockFilterChain()

        // when & then
        assertThatThrownBy {
            jwtAuthenticationFilter.doFilter(request, MockHttpServletResponse(), chain)
        }
            .isInstanceOf(GlobalException::class.java)
            .satisfies(ThrowingConsumer { ex ->
                assertThat((ex as GlobalException).errorCode).isEqualTo(JwtErrorCode.JWT_TOKEN_INVALID)
            })
        assertThat(chain.request).isNull()
    }

    @DisplayName("Authorization 헤더에 Bearer 접두사가 없으면 토큰이 없는 것으로 처리한다.")
    @Test
    fun protectedPathWithoutBearerPrefix() {
        // given
        val accessToken = jwtTokenProvider.createAccessToken(123L, Role.USER)
        val request = MockHttpServletRequest("GET", PROTECTED_URI)
        request.addHeader(AuthConstant.AUTH_HEADER, accessToken)
        val chain = MockFilterChain()

        // when
        jwtAuthenticationFilter.doFilter(request, MockHttpServletResponse(), chain)

        // then
        assertThat(currentAuthentication()).isNull()
        assertThat(chain.request).isNotNull
    }

    @DisplayName("permitAll 경로에 토큰 없이 요청하면 인증 정보 없이 다음 필터로 넘어간다.")
    @Test
    fun permitAllPathWithoutToken() {
        // given
        val request = createRequest(PERMIT_ALL_URI)
        val chain = MockFilterChain()

        // when
        jwtAuthenticationFilter.doFilter(request, MockHttpServletResponse(), chain)

        // then
        assertThat(currentAuthentication()).isNull()
        assertThat(chain.request).isNotNull
    }

    @DisplayName("permitAll 경로에 유효한 액세스 토큰으로 요청하면 인증 정보가 세팅된다.")
    @Test
    fun permitAllPathWithValidToken() {
        // given
        val accessToken = jwtTokenProvider.createAccessToken(123L, Role.USER)
        val request = createRequest(PERMIT_ALL_URI, accessToken)
        val chain = MockFilterChain()

        // when
        jwtAuthenticationFilter.doFilter(request, MockHttpServletResponse(), chain)

        // then
        assertThat(currentAuthentication()).isNotNull
        assertThat(chain.request).isNotNull
    }

    @DisplayName("permitAll 경로에 유효하지 않은 액세스 토큰으로 요청해도 예외 없이 다음 필터로 넘어간다.")
    @Test
    fun permitAllPathWithInvalidToken() {
        // given
        val request = createRequest(PERMIT_ALL_URI, "failToken")
        val chain = MockFilterChain()

        // when
        jwtAuthenticationFilter.doFilter(request, MockHttpServletResponse(), chain)

        // then
        assertThat(currentAuthentication()).isNull()
        assertThat(chain.request).isNotNull
    }

    @DisplayName("docs 경로에 쿠키 토큰으로 요청하면 인증 정보가 세팅된다.")
    @Test
    fun docsPathWithCookieToken() {
        // given
        val accessToken = jwtTokenProvider.createAccessToken(123L, Role.USER)
        val request = MockHttpServletRequest("GET", DOCS_URI)
        request.setCookies(Cookie(JwtConstant.DOCS_TOKEN_COOKIE_NAME, accessToken))
        val chain = MockFilterChain()

        // when
        jwtAuthenticationFilter.doFilter(request, MockHttpServletResponse(), chain)

        // then
        assertThat(currentAuthentication()).isNotNull
        assertThat(chain.request).isNotNull
    }

    @DisplayName("docs 경로에 쿠키 없이 요청하면 토큰 누락 예외가 발생한다.")
    @Test
    fun docsPathWithoutCookie() {
        // given
        val request = MockHttpServletRequest("GET", DOCS_URI)
        val chain = MockFilterChain()

        // when & then
        assertThatThrownBy {
            jwtAuthenticationFilter.doFilter(request, MockHttpServletResponse(), chain)
        }
            .isInstanceOf(GlobalException::class.java)
            .satisfies(ThrowingConsumer { ex ->
                assertThat((ex as GlobalException).errorCode).isEqualTo(JwtErrorCode.JWT_TOKEN_MISSING)
            })
    }
}
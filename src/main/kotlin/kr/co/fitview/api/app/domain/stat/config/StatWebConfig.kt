package kr.co.fitview.api.app.domain.stat.config

import kr.co.fitview.api.app.domain.stat.interceptor.StatInterceptor
import org.springframework.context.annotation.Configuration
import org.springframework.context.annotation.Profile
import org.springframework.web.servlet.config.annotation.InterceptorRegistry
import org.springframework.web.servlet.config.annotation.WebMvcConfigurer

@Configuration
@Profile("local")
class StatWebConfig(
    private val statInterceptor: StatInterceptor
) : WebMvcConfigurer {

    override fun addInterceptors(registry: InterceptorRegistry) {
        registry.addInterceptor(statInterceptor)
            .addPathPatterns("/api/**")
    }
}
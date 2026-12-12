package kr.co.fitview.api.app.domain.stat.service

import kr.co.fitview.api.app.domain.stat.entity.enums.ApiStatMethod
import kr.co.fitview.api.app.global.util.SecurityUtil
import org.slf4j.LoggerFactory
import org.springframework.stereotype.Service
import org.springframework.transaction.annotation.Propagation
import org.springframework.transaction.annotation.Transactional
import org.springframework.web.context.request.RequestContextHolder
import org.springframework.web.context.request.ServletRequestAttributes

@Service
@Transactional
class StatService(
    private val apiStatService: ApiStatService,
    private val activeMemberStatService: ActiveMemberStatService,
    private val securityUtil: SecurityUtil
) {

    @Transactional(propagation = Propagation.NOT_SUPPORTED)
    fun record(path: String, rawMethod: String) {
        increaseMemberUsage()
        increaseApiUsage(path, rawMethod)
    }

    private fun increaseMemberUsage() {
        val memberId = securityUtil.getMemberIdOrNull() ?: return
        activeMemberStatService.saveActiveMemberStat(memberId)
    }

    private fun increaseApiUsage(path: String, rawMethod: String) {
        val method = toApiStatMethod(rawMethod) ?: return
        apiStatService.increaseApiStat(path = path, method = method)
    }

    private fun toApiStatMethod(method: String): ApiStatMethod? =
        runCatching { ApiStatMethod.valueOf(method.uppercase()) }.getOrNull()
}



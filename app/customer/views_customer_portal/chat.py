"""chat - part of views_customer_portal (split from the old single file; logic unchanged)."""

import json
import logging

from ...shop_flags import flag_required
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.utils.timezone import now
from django.db import transaction
from django.core.cache import cache
from datetime import timedelta
from ...models import CompanyInfo, ChatConversation, ChatMessage, ChatTypingStatus, AdminPresence
from ...security.security_utils import safe_error

logger = logging.getLogger('app.customer.views_customer_portal')


FRESH_CHAT_THRESHOLD_MINUTES = 3






def _get_or_create_conversation(request, force_new=False):
    """
    Get/create a conversation for a customer or guest
    """
    fresh_threshold = timedelta(minutes=FRESH_CHAT_THRESHOLD_MINUTES)
    cutoff_time = now() - fresh_threshold
    
    if request.user.is_authenticated and hasattr(request.user, 'customer_profile'):
        customer = request.user.customer_profile.customer
        
        if force_new:
            ChatConversation.objects.filter(
                customer=customer,
                status='active'
            ).update(status='closed', closed_at=now())
            
            conversation = ChatConversation.objects.create(
                customer=customer,
                status='active',
                subject=f"Chat with {customer.name}"
            )
            
            session_conv_key = f'chat_conv_id_{customer.id}'
            request.session[session_conv_key] = conversation.id
            request.session.modified = True
            
            logger.info(f"💬 New chat forced for customer {customer.name} - #{conversation.id}")
            return conversation
        
        session_conv_key = f'chat_conv_id_{customer.id}'
        session_conv_id = request.session.get(session_conv_key)
        
        if session_conv_id:
            conversation = ChatConversation.objects.filter(
                id=session_conv_id,
                customer=customer,
                status='active'
            ).first()
            
            if conversation:
                if conversation.last_message_at and conversation.last_message_at >= cutoff_time:
                    logger.info(f"♻️ Reusing session chat #{conversation.id}")
                    return conversation
        
        conversation = ChatConversation.objects.filter(
            customer=customer,
            status='active',
            last_message_at__gte=cutoff_time
        ).order_by('-last_message_at').first()
        
        if conversation:
            request.session[session_conv_key] = conversation.id
            request.session.modified = True
            logger.info(f"♻️ Found recent chat #{conversation.id}")
            return conversation
        
        old_count = ChatConversation.objects.filter(
            customer=customer,
            status='active'
        ).update(status='closed', closed_at=now())
        
        conversation = ChatConversation.objects.create(
            customer=customer,
            status='active',
            subject=f"Chat with {customer.name}"
        )
        
        request.session[session_conv_key] = conversation.id
        request.session.modified = True
        
        logger.info(f"💬 New chat #{conversation.id} for {customer.name} (closed {old_count} old)")
        return conversation
    
    if not request.session.session_key:
        request.session.create()
    session_key = request.session.session_key
    
    if force_new:
        ChatConversation.objects.filter(
            session_key=session_key,
            status='active'
        ).update(status='closed', closed_at=now())
        
        conversation = ChatConversation.objects.create(
            session_key=session_key,
            status='active',
            guest_name=request.session.get('guest_name', 'Guest')
        )
        
        session_conv_key = f'chat_conv_id_{session_key[:20]}'
        request.session[session_conv_key] = conversation.id
        request.session.modified = True
        
        logger.info(f"💬 New guest chat forced #{conversation.id}")
        return conversation
    
    session_conv_key = f'chat_conv_id_{session_key[:20]}'
    session_conv_id = request.session.get(session_conv_key)
    
    if session_conv_id:
        conversation = ChatConversation.objects.filter(
            id=session_conv_id,
            session_key=session_key,
            status='active'
        ).first()
        
        if conversation:
            if conversation.last_message_at and conversation.last_message_at >= cutoff_time:
                logger.info(f"♻️ Reusing session guest chat #{conversation.id}")
                return conversation
    
    conversation = ChatConversation.objects.filter(
        session_key=session_key,
        status='active',
        last_message_at__gte=cutoff_time
    ).order_by('-last_message_at').first()
    
    if conversation:
        request.session[session_conv_key] = conversation.id
        request.session.modified = True
        logger.info(f"♻️ Found recent guest chat #{conversation.id}")
        return conversation
    
    old_count = ChatConversation.objects.filter(
        session_key=session_key,
        status='active'
    ).update(status='closed', closed_at=now())
    
    conversation = ChatConversation.objects.create(
        session_key=session_key,
        status='active',
        guest_name=request.session.get('guest_name', 'Guest')
    )
    
    request.session[session_conv_key] = conversation.id
    request.session.modified = True
    
    logger.info(f"💬 New guest chat #{conversation.id} (closed {old_count} old)")
    return conversation


@require_POST
@flag_required('shop_chat_enabled', json=True)
def chat_send_message(request):
    """Customer message bheje"""
    
    try:
        data = json.loads(request.body)
        message_text = data.get('message', '').strip()
        guest_name = data.get('guest_name', '').strip()
        guest_phone = data.get('guest_phone', '').strip()
        
        if not message_text:
            return JsonResponse({'success': False, 'message': 'Message is empty'})
        
        if len(message_text) > 2000:
            return JsonResponse({'success': False, 'message': 'Message bohot lamba (max 2000 chars)'})
        
        session_key_for_rate = request.session.session_key or 'anonymous'
        rate_key = f'chat_rate_{session_key_for_rate}'
        message_count = cache.get(rate_key, 0)
        
        if message_count >= 10:
            return JsonResponse({
                'success': False, 
                'message': '⚠️ Too many messages! Wait 1 minute and try again.'
            })
        
        cache.set(rate_key, message_count + 1, 60)
        
        with transaction.atomic():
            conversation = _get_or_create_conversation(request)
            conversation = ChatConversation.objects.select_for_update().get(pk=conversation.pk)
            
            if not conversation.customer:
                update_fields = []
                
                if guest_name:
                    conversation.guest_name = guest_name
                    update_fields.append('guest_name')
                elif not conversation.guest_name:
                    conversation.guest_name = f"Guest #{conversation.id}"
                    update_fields.append('guest_name')
                
                if guest_phone:
                    conversation.guest_phone = guest_phone
                    update_fields.append('guest_phone')
                
                if update_fields:
                    conversation.save(update_fields=update_fields)
            
            chat_message = ChatMessage(
                conversation=conversation,
                sender_type='customer',
                sender=request.user if request.user.is_authenticated else None,
                message=message_text
            )
            
            if request.FILES.get('attachment'):
                attachment = request.FILES['attachment']
                if attachment.size > 5 * 1024 * 1024:
                    return JsonResponse({
                        'success': False, 
                        'message': '❌ File bohot bara! Max 5MB allowed.'
                    })
                chat_message.attachment = attachment
                chat_message.attachment_name = attachment.name
            
            chat_message.save()
            
            conversation.last_message_at = now()
            conversation.last_message_preview = message_text[:100]
            conversation.admin_unread_count += 1
            conversation.save(update_fields=[
                'last_message_at', 'last_message_preview', 'admin_unread_count'
            ])
        
        admin_online = AdminPresence.is_any_admin_live(seconds=60)
        
        if not admin_online:
            try:
                from ...ai.chatbot_engine import CustomerChatbot
                
                chatbot = CustomerChatbot(
                    user=request.user if request.user.is_authenticated else None
                )
                ai_response = chatbot.get_response(message_text)
                
                if ai_response:
                    ai_msg = ChatMessage.objects.create(
                        conversation=conversation,
                        sender_type='system',
                        message=ai_response
                    )
                    
                    conversation.last_message_at = now()
                    conversation.last_message_preview = ai_response[:100]
                    conversation.customer_unread_count += 1
                    conversation.save(update_fields=[
                        'last_message_at', 'last_message_preview', 'customer_unread_count'
                    ])
                    
                    logger.info(f"🤖 Customer AI reply sent to conversation #{conversation.id}")
                    
            except Exception as e:
                logger.error(f"AI chatbot error: {e}")
                try:
                    company = CompanyInfo.objects.first()
                    contact_info = company.contact_number if company else 'N/A'
                    
                    auto_msg = ChatMessage.objects.create(
                        conversation=conversation,
                        sender_type='system',
                        message=(
                            f"👋 Thank you! We have received your message.\n\n"
                            f"Our team is offline right now. We usually reply within 1 hour.\n\n"
                            f"⏰ Support Hours: 9 AM - 10 PM\n"
                            f"📞 Urgent? Contact: {contact_info}"
                        )
                    )
                    conversation.last_message_preview = auto_msg.message[:100]
                    conversation.customer_unread_count += 1
                    conversation.save(update_fields=['last_message_preview', 'customer_unread_count'])
                except Exception as fe:
                    logger.error(f"Fallback auto-reply error: {fe}")
        
        try:
            from ...models import Notification
            from django.contrib.auth.models import User
            
            admin_users = User.objects.filter(is_staff=True, is_active=True)
            customer_display = conversation.get_display_name()
            
            for admin in admin_users:
                try:
                    Notification.send(
                        user=admin,
                        title=f"💬 New Chat: {customer_display}",
                        message=message_text[:150],
                        notification_type='info',
                        category='system',
                        link=f"/admin-chat/{conversation.id}/"
                    )
                except Exception as ne:
                    logger.error(f"Notification error: {ne}")
                
                if admin.email:
                    try:
                        from ...utils.email_helper import send_chat_notification_email
                        
                        chat_link = request.build_absolute_uri(
                            f'/admin-chat/{conversation.id}/'
                        )
                        
                        send_chat_notification_email(
                            admin_email=admin.email,
                            customer_name=customer_display,
                            customer_phone=conversation.guest_phone or (
                                conversation.customer.contact_number 
                                if conversation.customer else ''
                            ),
                            message_preview=message_text[:300],
                            chat_link=chat_link,
                            is_guest=not conversation.customer,
                            unread_count=conversation.admin_unread_count
                        )
                    except Exception as ee:
                        logger.error(f"Email error: {ee}")
            
            logger.info(f"✅ Admin notified for conversation #{conversation.id}")
            
        except Exception as e:
            logger.error(f"Admin notification error: {e}")
        
        return JsonResponse({
            'success': True,
            'message_id': chat_message.id,
            'timestamp': chat_message.created_at.strftime('%I:%M %p'),
            'conversation_id': conversation.id,
            'admin_online': admin_online,
        })
        
    except Exception as e:
        logger.error(f"Chat send error: {e}")
        return JsonResponse({'success': False, 'message': safe_error(e)})


@flag_required('shop_chat_enabled', json=True)
def chat_get_messages(request):
    try:
        after_id = request.GET.get('after_id', 0)
        try:
            after_id = int(after_id)
        except (ValueError, TypeError):
            after_id = 0
        
        force_new = request.GET.get('new_chat') == 'true'
        
        conversation = _get_or_create_conversation(request, force_new=force_new)
        
        current_conv_id = request.GET.get('conversation_id')
        is_new_conversation = False
        
        if current_conv_id:
            try:
                if int(current_conv_id) != conversation.id:
                    is_new_conversation = True
            except (ValueError, TypeError):
                is_new_conversation = True
        else:
            is_new_conversation = True
        
        messages_qs = conversation.messages.filter(
            id__gt=after_id
        ).order_by('created_at')[:50]
        
        messages_data = []
        for msg in messages_qs:
            messages_data.append({
                'id': msg.id,
                'sender_type': msg.sender_type,
                'sender_name': msg.sender.get_full_name() if msg.sender else (
                    conversation.get_display_name() if msg.sender_type == 'customer' else 'Support'
                ),
                'message': msg.message,
                'attachment_url': msg.attachment.url if msg.attachment else None,
                'attachment_name': msg.attachment_name,
                'created_at': msg.created_at.strftime('%I:%M %p'),
                'is_read': msg.is_read,
            })
            
            if msg.sender_type == 'admin' and not msg.is_read:
                msg.mark_read()
        
        if conversation.customer_unread_count > 0:
            conversation.customer_unread_count = 0
            conversation.save(update_fields=['customer_unread_count'])
        
        typing, _ = ChatTypingStatus.objects.get_or_create(conversation=conversation)
        
        return JsonResponse({
            'success': True,
            'messages': messages_data,
            'conversation_id': conversation.id,
            'is_new_conversation': is_new_conversation,
            'status': conversation.status,
            'is_admin_typing': typing.is_admin_typing,
        })
        
    except Exception as e:
        logger.error(f"Chat get error: {e}")
        return JsonResponse({'success': False, 'message': safe_error(e), 'messages': []})


@require_POST
@flag_required('shop_chat_enabled', json=True)
def chat_new(request):
    try:
        if request.user.is_authenticated and hasattr(request.user, 'customer_profile'):
            customer = request.user.customer_profile.customer
            
            old_count = ChatConversation.objects.filter(
                customer=customer,
                status='active'
            ).update(status='closed', closed_at=now())
            
            session_key_name = f'chat_conv_id_{customer.id}'
            if session_key_name in request.session:
                del request.session[session_key_name]
                request.session.modified = True
                
        else:
            session_key_val = request.session.session_key
            if session_key_val:
                old_count = ChatConversation.objects.filter(
                    session_key=session_key_val,
                    status='active'
                ).update(status='closed', closed_at=now())
                
                session_key_name = f'chat_conv_id_{session_key_val[:20]}'
                if session_key_name in request.session:
                    del request.session[session_key_name]
                    request.session.modified = True
            else:
                old_count = 0
        
        request.session.modified = True
        
        conversation = _get_or_create_conversation(request, force_new=True)
        
        logger.info(f"💬 User started new chat #{conversation.id} (closed {old_count} old)")
        
        return JsonResponse({
            'success': True,
            'conversation_id': conversation.id,
            'message': '✅ New chat started!'
        })
        
    except Exception as e:
        logger.error(f"New chat error: {e}")
        return JsonResponse({'success': False, 'message': safe_error(e)})


@require_POST
@flag_required('shop_chat_enabled', json=True)
def chat_typing(request):
    try:
        data = json.loads(request.body)
        is_typing = data.get('is_typing', False)
        
        conversation = _get_or_create_conversation(request)
        typing, _ = ChatTypingStatus.objects.get_or_create(conversation=conversation)
        typing.is_customer_typing = bool(is_typing)
        typing.save(update_fields=['is_customer_typing', 'updated_at'])
        
        return JsonResponse({'success': True})
        
    except Exception as e:
        return JsonResponse({'success': False, 'message': safe_error(e)})


@flag_required('shop_chat_enabled', json=True)
def chat_unread_count(request):
    try:
        conversation = _get_or_create_conversation(request)
        
        unread = conversation.messages.filter(
            sender_type__in=['admin', 'system'],
            is_read=False
        ).count()
        
        return JsonResponse({
            'success': True,
            'unread_count': unread,
        })
    except Exception as e:
        return JsonResponse({'success': False, 'unread_count': 0})


@require_POST
@flag_required('shop_chat_enabled', json=True)
def chat_close(request):
    try:
        conversation = _get_or_create_conversation(request)
        conversation.status = 'closed'
        conversation.closed_at = now()
        conversation.save(update_fields=['status', 'closed_at'])
        
        return JsonResponse({
            'success': True,
            'message': 'The chat has been closed.'
        })
    except Exception as e:
        return JsonResponse({'success': False, 'message': safe_error(e)})

import logging
from typing import Any, Awaitable, Callable, Dict

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.filters import Command, CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)
from aiogram.types.base import TelegramObject
from sqlalchemy import and_, func, or_, select

from .config import settings
from .db import Complaint, Like, Match, User, async_session, get_user
from .keyboards import admin_complaint_kb, lang_kb, like_kb, looking_kb, main_menu
from .texts import looking_label, t

logger = logging.getLogger("bondglow.handlers")

router = Router()


# ====================== FSM ======================
class Reg(StatesGroup):
    language = State()
    name = State()
    age = State()
    country = State()
    city = State()
    looking_for = State()
    description = State()
    photo = State()


class ChatFSM(StatesGroup):
    messaging = State()


class ComplaintFSM(StatesGroup):
    reason = State()


# ====================== АНТИ-БАН МИДЛВАРЕ ======================
class BanMiddleware:
    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        tg_user = data.get("event_from_user")
        if tg_user is not None and not tg_user.is_bot:
            async with async_session() as session:
                db_user = await get_user(session, tg_user.id)
            if db_user and db_user.is_banned:
                logger.info("Заблокированный пользователь %s попытался обратиться к боту", tg_user.id)
                if isinstance(event, Message):
                    await event.answer(t(db_user.language, "banned"))
                else:
                    await event.answer(t(db_user.language, "banned"), show_alert=True)
                return
        return await handler(event, data)


# ====================== ВСПОМОГАТЕЛЬНОЕ ======================
def profile_caption(target: User) -> str:
    return (
        f"<b>{target.name}</b>, {target.age}\n"
        f"📍 {target.country}, {target.city}\n\n"
        f"{target.description}"
    )


async def send_profile_card(message: Message, target: User, lang: str) -> None:
    try:
        await message.answer_photo(
            photo=target.photo_id,
            caption=profile_caption(target),
            reply_markup=like_kb(target.id, lang),
        )
    except (TelegramBadRequest, TelegramForbiddenError) as e:
        logger.warning("Не удалось отправить фото анкеты %s: %s", target.id, e)
        await message.answer(profile_caption(target), reply_markup=like_kb(target.id, lang))


async def show_next_profile(message: Message, me: User) -> None:
    async with async_session() as session:
        liked_subquery = select(Like.to_user_id).where(Like.from_user_id == me.id)
        result = await session.execute(
            select(User)
            .where(User.id != me.id, User.is_banned.is_(False), ~User.id.in_(liked_subquery))
            .order_by(func.random())
            .limit(1)
        )
        target = result.scalar_one_or_none()

    if not target:
        await message.answer(t(me.language, "no_profiles"), reply_markup=main_menu(me.language))
        return

    logger.info("Пользователю %s показана анкета %s", me.id, target.id)
    await send_profile_card(message, target, me.language)


async def notify_user(bot: Bot, user_id: int, text: str, lang: str) -> None:
    try:
        await bot.send_message(user_id, text, reply_markup=main_menu(lang))
    except (TelegramBadRequest, TelegramForbiddenError) as e:
        logger.warning("Не удалось уведомить пользователя %s: %s", user_id, e)


# ====================== СТАРТ И РЕГИСТРАЦИЯ ======================
@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    async with async_session() as session:
        user = await get_user(session, message.from_user.id)

    if user and user.name:
        await state.clear()
        await message.answer(t(user.language, "profile_done"), reply_markup=main_menu(user.language))
        return

    logger.info("Новая регистрация: %s", message.from_user.id)
    await state.set_state(Reg.language)
    await message.answer(
        "Привет! Добро пожаловать в BondGlow.\nChoose language / Оберіть мову:",
        reply_markup=lang_kb(),
    )


@router.callback_query(F.data.startswith("lang_"))
async def set_language(callback: CallbackQuery, state: FSMContext) -> None:
    lang = callback.data.split("_")[1]
    await state.update_data(language=lang)
    await state.set_state(Reg.name)
    await callback.message.edit_text(t(lang, "reg_name"))
    await callback.answer()


@router.message(Reg.name, F.text)
async def reg_name(message: Message, state: FSMContext) -> None:
    await state.update_data(name=message.text.strip())
    data = await state.get_data()
    await state.set_state(Reg.age)
    await message.answer(t(data["language"], "reg_age"))


@router.message(Reg.age, F.text)
async def reg_age(message: Message, state: FSMContext) -> None:
    if not message.text.strip().isdigit() or not (18 <= int(message.text.strip()) <= 80):
        data = await state.get_data()
        await message.answer(t(data.get("language", "ru"), "reg_age_invalid"))
        return
    await state.update_data(age=int(message.text.strip()))
    data = await state.get_data()
    await state.set_state(Reg.country)
    await message.answer(t(data["language"], "reg_country"))


@router.message(Reg.country, F.text)
async def reg_country(message: Message, state: FSMContext) -> None:
    await state.update_data(country=message.text.strip())
    data = await state.get_data()
    await state.set_state(Reg.city)
    await message.answer(t(data["language"], "reg_city"))


@router.message(Reg.city, F.text)
async def reg_city(message: Message, state: FSMContext) -> None:
    await state.update_data(city=message.text.strip())
    data = await state.get_data()
    await state.set_state(Reg.looking_for)
    data = await state.get_data()
    await message.answer(t(data["language"], "reg_looking"), reply_markup=looking_kb(data["language"]))


@router.callback_query(F.data.startswith("look_"))
async def reg_looking(callback: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(looking_for=callback.data.split("_")[1])
    data = await state.get_data()
    await state.set_state(Reg.description)
    await callback.message.edit_text(t(data["language"], "reg_desc"))
    await callback.answer()


@router.message(Reg.description, F.text)
async def reg_desc(message: Message, state: FSMContext) -> None:
    await state.update_data(description=message.text.strip())
    data = await state.get_data()
    await state.set_state(Reg.photo)
    await message.answer(t(data["language"], "reg_photo"))


@router.message(Reg.photo, F.photo)
async def reg_photo(message: Message, state: FSMContext) -> None:
    photo_id = message.photo[-1].file_id
    data = await state.get_data()
    lang = data.get("language", "ru")

    async with async_session() as session:
        user = User(
            id=message.from_user.id,
            username=message.from_user.username,
            language=lang,
            name=data.get("name"),
            age=data.get("age"),
            country=data.get("country"),
            city=data.get("city"),
            looking_for=data.get("looking_for"),
            description=data.get("description"),
            photo_id=photo_id,
        )
        await session.merge(user)
        await session.commit()

    await state.clear()
    logger.info("Анкета создана: %s (%s)", message.from_user.id, data.get("name"))
    await message.answer(t(lang, "profile_done"), reply_markup=main_menu(lang))


@router.message(Reg.photo)
async def reg_photo_invalid(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    await message.answer(t(data.get("language", "ru"), "reg_photo_invalid"))


# ====================== ПРОСМОТР АНКЕТ И ЛАЙКИ ======================
@router.callback_query(F.data == "browse")
async def browse_profiles(callback: CallbackQuery) -> None:
    async with async_session() as session:
        me = await get_user(session, callback.from_user.id)

    if not me or not me.name:
        await callback.answer(t("ru", "not_registered"), show_alert=True)
        return

    await show_next_profile(callback.message, me)
    await callback.answer()


@router.callback_query(F.data.startswith("like_") | F.data.startswith("dislike_"))
async def process_like(callback: CallbackQuery) -> None:
    action, target_id_str = callback.data.split("_", 1)
    if not target_id_str.isdigit():
        await callback.answer()
        return

    target_id = int(target_id_str)
    from_id = callback.from_user.id
    is_like = action == "like"

    async with async_session() as session:
        me = await get_user(session, from_id)
        if not me:
            await callback.answer(t("ru", "not_registered"), show_alert=True)
            return

        existing_match = await session.execute(
            select(Match).where(
                or_(
                    and_(Match.user1_id == from_id, Match.user2_id == target_id),
                    and_(Match.user1_id == target_id, Match.user2_id == from_id),
                )
            )
        )
        if existing_match.scalar_one_or_none():
            await show_next_profile(callback.message, me)
            await callback.answer()
            return

        session.add(Like(from_user_id=from_id, to_user_id=target_id, is_like=is_like))
        await session.commit()

        if is_like:
            mirror_result = await session.execute(
                select(Like).where(
                    and_(
                        Like.from_user_id == target_id,
                        Like.to_user_id == from_id,
                        Like.is_like.is_(True),
                    )
                )
            )
            if mirror_result.scalar_one_or_none():
                session.add(Match(user1_id=from_id, user2_id=target_id))
                await session.commit()
                logger.info("🔥 Новый матч: %s + %s", from_id, target_id)

                target_user = await get_user(session, target_id)
                await notify_user(callback.bot, from_id, t(me.language, "match"), me.language)
                if target_user:
                    await notify_user(
                        callback.bot, target_id, t(target_user.language, "match"), target_user.language
                    )

    try:
        await callback.message.delete()
    except TelegramBadRequest:
        pass
    await show_next_profile(callback.message, me)
    await callback.answer()


# ====================== ЖАЛОБЫ ======================
@router.callback_query(F.data.startswith("complain_"))
async def process_complaint_start(callback: CallbackQuery, state: FSMContext) -> None:
    target_id_str = callback.data.split("_", 1)[1]
    if not target_id_str.isdigit():
        await callback.answer()
        return

    await state.update_data(complain_to=int(target_id_str))
    await state.set_state(ComplaintFSM.reason)
    await callback.message.answer(t("ru", "complaint_reason"))
    await callback.answer()


@router.message(ComplaintFSM.reason, F.text)
async def process_complaint_finish(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    target_id = data.get("complain_to")
    reason = message.text.strip()
    from_id = message.from_user.id

    async with async_session() as session:
        me = await get_user(session, from_id)
        complaint = Complaint(from_user_id=from_id, to_user_id=target_id, reason=reason)
        session.add(complaint)
        await session.commit()
        complaint_id = complaint.id

    await state.clear()
    logger.info("Новая жалоба #%s: %s → %s", complaint_id, from_id, target_id)

    lang = me.language if me else "ru"
    await message.answer(t(lang, "complaint_sent"), reply_markup=main_menu(lang))

    await message.bot.send_message(
        settings.admin_id,
        f"🚨 <b>Новая жалоба #{complaint_id}</b>\n\n"
        f"От кого: <code>{from_id}</code>\n"
        f"На кого: <code>{target_id}</code>\n"
        f"Причина: {reason}",
        reply_markup=admin_complaint_kb(complaint_id, target_id),
    )


# ====================== АДМИНКА ======================
def is_admin(callback: CallbackQuery) -> bool:
    return callback.from_user.id == settings.admin_id


@router.callback_query(F.data.startswith("adm_req_"))
async def admin_request_materials(callback: CallbackQuery) -> None:
    if not is_admin(callback):
        await callback.answer("У вас нет прав администратора.", show_alert=True)
        return

    complaint_id = int(callback.data.split("_")[2])
    async with async_session() as session:
        result = await session.execute(select(Complaint).where(Complaint.id == complaint_id))
        complaint = result.scalar_one_or_none()
        if not complaint:
            await callback.answer("Жалоба не найдена.", show_alert=True)
            return

        target_user = await get_user(session, complaint.to_user_id)
        if not target_user:
            await callback.answer("Пользователь не найден в базе.", show_alert=True)
            return

    text = (
        f"📁 <b>Материалы по жалобе #{complaint_id}</b>\n\n"
        f"ID: <code>{target_user.id}</code>\n"
        f"Username: @{target_user.username}\n"
        f"Имя: {target_user.name}, {target_user.age}\n"
        f"Город: {target_user.country}, {target_user.city}\n"
        f"Описание: {target_user.description}"
    )
    try:
        await callback.bot.send_photo(settings.admin_id, photo=target_user.photo_id, caption=text)
    except (TelegramBadRequest, TelegramForbiddenError) as e:
        logger.warning("Не удалось отправить материалы жалобы #%s: %s", complaint_id, e)
        await callback.answer("Не удалось отправить материалы.", show_alert=True)
        return
    await callback.answer("Материалы успешно отправлены.")


@router.callback_query(F.data.startswith("adm_ban_"))
async def admin_ban_user(callback: CallbackQuery) -> None:
    if not is_admin(callback):
        await callback.answer("У вас нет прав администратора.", show_alert=True)
        return

    target_id = int(callback.data.split("_")[2])
    async with async_session() as session:
        user = await get_user(session, target_id)
        if not user:
            await callback.answer("Пользователь не найден в базе.", show_alert=True)
            return
        user.is_banned = True
        await session.commit()

    logger.warning("Админ забанил пользователя %s", target_id)
    await callback.message.edit_text(f"🚫 Пользователь <code>{target_id}</code> заблокирован.")
    await callback.answer("Пользователь заблокирован.")


# ====================== ЧАТЫ ПОСЛЕ МАТЧА ======================
@router.callback_query(F.data == "my_chats")
async def show_my_chats(callback: CallbackQuery) -> None:
    async with async_session() as session:
        me = await get_user(session, callback.from_user.id)
        if not me:
            await callback.answer(t("ru", "not_registered"), show_alert=True)
            return

        result = await session.execute(
            select(Match).where(
                and_(
                    or_(Match.user1_id == me.id, Match.user2_id == me.id),
                    Match.is_active.is_(True),
                )
            )
        )
        matches = result.scalars().all()

        keyboard = []
        for match in matches:
            partner_id = match.user2_id if match.user1_id == me.id else match.user1_id
            partner = await get_user(session, partner_id)
            if partner and partner.name:
                keyboard.append(
                    [
                        InlineKeyboardButton(
                            text=f"💬 {partner.name}, {partner.age}",
                            callback_data=f"chat_with_{partner_id}",
                        )
                    ]
                )

    if not keyboard:
        await callback.answer(t(me.language, "no_chats"), show_alert=True)
        return

    keyboard.append([InlineKeyboardButton(text="🏠 В меню", callback_data="browse")])
    await callback.message.edit_text(
        t(me.language, "choose_chat"), reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("chat_with_"))
async def open_chat(callback: CallbackQuery, state: FSMContext) -> None:
    partner_id_str = callback.data.split("_")[2]
    if not partner_id_str.isdigit():
        await callback.answer()
        return

    partner_id = int(partner_id_str)
    async with async_session() as session:
        me = await get_user(session, callback.from_user.id)
        partner = await get_user(session, partner_id)
        if not me or not partner:
            await callback.answer(t("ru", "not_found"), show_alert=True)
            return

        match_result = await session.execute(
            select(Match).where(
                and_(
                    or_(
                        and_(Match.user1_id == me.id, Match.user2_id == partner_id),
                        and_(Match.user1_id == partner_id, Match.user2_id == me.id),
                    ),
                    Match.is_active.is_(True),
                )
            )
        )
        if not match_result.scalar_one_or_none():
            await callback.answer(t("ru", "not_found"), show_alert=True)
            return

    await state.set_state(ChatFSM.messaging)
    await state.update_data(partner_id=partner_id, language=me.language)
    logger.info("Пользователь %s открыл чат с %s", me.id, partner_id)
    await callback.message.edit_text(t(me.language, "chat_started", name=partner.name))
    await callback.answer()


@router.message(Command("exit"), StateFilter(ChatFSM.messaging))
async def exit_chat(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    await state.clear()
    logger.info("Пользователь %s вышел из чата", message.from_user.id)
    await message.answer(t(data.get("language", "ru"), "exited_chat"))


@router.message(StateFilter(ChatFSM.messaging))
async def relay_chat_message(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    partner_id = data.get("partner_id")
    if not partner_id:
        await state.clear()
        return

    try:
        await message.copy_to(partner_id)
    except (TelegramBadRequest, TelegramForbiddenError) as e:
        logger.warning("Сообщение от %s к %s не доставлено: %s", message.from_user.id, partner_id, e)
        await message.answer(t("ru", "chat_copy_failed"))


# ====================== МОЯ АНКЕТА ======================
@router.callback_query(F.data == "my_profile")
async def show_my_profile(callback: CallbackQuery) -> None:
    async with async_session() as session:
        me = await get_user(session, callback.from_user.id)

    if not me:
        await callback.answer(t("ru", "not_found"), show_alert=True)
        return

    text = (
        f"<b>{t(me.language, 'profile_caption')}</b>\n\n"
        f"<b>{me.name}</b>, {me.age}\n"
        f"🔎 {t(me.language, 'reg_looking')} {looking_label(me.language, me.looking_for or 'any')}\n"
        f"📍 {me.country}, {me.city}\n"
        f"⭐ {me.rating:.1f} ({me.rating_count})\n\n"
        f"{me.description}"
    )
    try:
        await callback.message.answer_photo(photo=me.photo_id, caption=text)
    except (TelegramBadRequest, TelegramForbiddenError) as e:
        logger.warning("Не удалось показать анкету %s: %s", me.id, e)
        await callback.message.answer(text)
    await callback.answer()
